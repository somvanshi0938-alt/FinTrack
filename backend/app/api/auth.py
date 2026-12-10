"""Authentication, session rotation, profile, preferences, data export, and account deletion routes."""

from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
import jwt
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_write_access
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token_jti,
    verify_password,
)
from app.database.session import get_db
from app.models.finance import Account, Transaction
from app.models.planning import Budget, RecurringRule, SavingsGoal
from app.models.user import User, UserPreference, UserSession
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    PreferenceResponse,
    PreferenceUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_session_tokens(db: Session, user: User, request: Request) -> TokenResponse:
    settings = get_settings()
    session = UserSession(
        user_id=user.id,
        refresh_token_hash="pending",
        user_agent=(request.headers.get("user-agent") or "")[:250],
        ip_address=get_client_ip(request),
        expires_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()

    refresh_token, jti, expires_at = create_refresh_token(user.id, session.id)
    session.refresh_token_hash = hash_token_jti(jti)
    session.expires_at = expires_at
    access_token = create_access_token(user.id, user.role, session.id)
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    # Public registration strictly assigns 'standard' role (never admin)
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="standard",
        default_currency=payload.default_currency.upper(),
    )
    db.add(user)
    db.flush()
    db.add(UserPreference(user_id=user.id))
    record_audit(
        db,
        user_id=user.id,
        actor_role="standard",
        action="user_registered",
        resource_type="user",
        resource_id=user.id,
        ip_address=get_client_ip(request),
    )
    return _issue_session_tokens(db, user, request)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit(
            db,
            user_id=user.id if user else None,
            actor_role="anonymous",
            action="login_failed",
            resource_type="session",
            status="failed",
            details=f"Failed login attempt for {email}",
            ip_address=get_client_ip(request),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    record_audit(
        db,
        user_id=user.id,
        actor_role=user.role,
        action="login_success",
        resource_type="session",
        ip_address=get_client_ip(request),
    )
    return _issue_session_tokens(db, user, request)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = decoded.get("sub")
    session_id = decoded.get("sid")
    jti = decoded.get("jti")
    if not user_id or not session_id or not jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed refresh token")

    session = db.query(UserSession).filter(UserSession.id == session_id, UserSession.user_id == user_id).first()
    if not session or session.revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session revoked")

    if session.refresh_token_hash != hash_token_jti(jti):
        # Refresh token reuse detected -> revoke session immediately
        session.revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not active")

    # Rotate refresh token
    new_refresh, new_jti, new_exp = create_refresh_token(user.id, session.id)
    session.refresh_token_hash = hash_token_jti(new_jti)
    session.expires_at = new_exp
    new_access = create_access_token(user.id, user.role, session.id)
    db.commit()

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.refresh_token:
        try:
            decoded = decode_token(payload.refresh_token)
            sid = decoded.get("sid")
            if sid:
                session = (
                    db.query(UserSession)
                    .filter(UserSession.id == sid, UserSession.user_id == current_user.id)
                    .first()
                )
                if session:
                    session.revoked = True
        except jwt.PyJWTError:
            pass
    else:
        db.query(UserSession).filter(UserSession.user_id == current_user.id).update({"revoked": True})

    record_audit(
        db,
        user_id=current_user.id,
        actor_role=current_user.role,
        action="logout",
        resource_type="session",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.default_currency is not None:
        current_user.default_currency = payload.default_currency.upper()
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/preferences", response_model=PreferenceResponse)
def get_preferences(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return PreferenceResponse.model_validate(pref)


@router.patch("/preferences", response_model=PreferenceResponse)
def update_preferences(
    payload: PreferenceUpdateRequest,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(pref, field, val)
    db.commit()
    db.refresh(pref)
    return PreferenceResponse.model_validate(pref)


@router.get("/export")
def export_my_data(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Export all personal financial data owned by the authenticated user."""
    accounts = db.query(Account).filter(Account.user_id == current_user.id).all()
    txs = db.query(Transaction).filter(Transaction.user_id == current_user.id).all()
    budgets = db.query(Budget).filter(Budget.user_id == current_user.id).all()
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).all()
    rules = db.query(RecurringRule).filter(RecurringRule.user_id == current_user.id).all()

    bundle = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": {"id": current_user.id, "email": current_user.email, "full_name": current_user.full_name},
        "accounts": [
            {"id": a.id, "name": a.name, "type": a.account_type, "currency": a.currency, "balance": str(a.current_balance)}
            for a in accounts
        ],
        "transactions": [
            {
                "id": t.id,
                "account_id": t.account_id,
                "amount": str(t.amount),
                "type": t.transaction_type,
                "currency": t.currency,
                "merchant": t.merchant,
                "description": t.description,
                "date": t.transaction_date.isoformat(),
            }
            for t in txs
        ],
        "budgets": [{"id": b.id, "name": b.name, "limit": str(b.limit_amount), "currency": b.currency} for b in budgets],
        "savings_goals": [{"id": g.id, "name": g.name, "target": str(g.target_amount), "current": str(g.current_amount)} for g in goals],
        "recurring_rules": [{"id": r.id, "name": r.name, "amount": str(r.amount), "frequency": r.frequency} for r in rules],
    }
    return Response(
        content=json.dumps(bundle, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=fintrackk_account_export.json"},
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    request: Request,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    record_audit(
        db,
        user_id=current_user.id,
        actor_role=current_user.role,
        action="user_deleted",
        resource_type="user",
        resource_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
