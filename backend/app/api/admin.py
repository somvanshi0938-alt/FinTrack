"""Administrator routes: user/status management, system health, model versions, and audit logs."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_admin
from app.core.cache import cache
from app.database.session import get_db
from app.models.intelligence import CategorizationModelVersion, ImportJob
from app.models.user import AuditLog, User
from app.schemas.auth import AdminUserUpdateRequest, AuditLogResponse, UserResponse
from app.services.audit_service import record_audit
from app.services.finance_service import process_due_recurring_rules

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/users", response_model=List[UserResponse])
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    # Deliberately returns only user identity/status metadata—no private transactions
    return db.query(User).order_by(User.created_at.desc()).all()


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user_status(
    user_id: str,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == admin.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admin cannot deactivate own account")

    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.role is not None:
        target.role = payload.role

    record_audit(
        db,
        user_id=admin.id,
        actor_role=admin.role,
        action="admin_user_updated",
        resource_type="user",
        resource_id=target.id,
        details=f"is_active={target.is_active}, role={target.role}",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(target)
    return UserResponse.model_validate(target)


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(
    limit: int = 100,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()


@router.get("/models")
def list_model_versions(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    models = db.query(CategorizationModelVersion).order_by(CategorizationModelVersion.trained_at.desc()).all()
    return [
        {
            "id": m.id,
            "version": m.version,
            "algorithm": m.algorithm,
            "dataset_name": m.dataset_name,
            "accuracy": m.accuracy,
            "precision_macro": m.precision_macro,
            "recall_macro": m.recall_macro,
            "f1_macro": m.f1_macro,
            "is_active": m.is_active,
            "trained_at": m.trained_at.isoformat(),
        }
        for m in models
    ]


@router.get("/system-health")
def system_health(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    cache_mode = cache.ping()
    total_users = db.query(User).count()
    total_imports = db.query(ImportJob).count()
    failed_imports = db.query(ImportJob).filter(ImportJob.failed_rows > 0).count()
    return {
        "database": "healthy" if db_ok else "unhealthy",
        "cache_backend": cache_mode,
        "total_users": total_users,
        "total_import_jobs": total_imports,
        "imports_with_row_errors": failed_imports,
    }


@router.post("/jobs/run-recurring")
def trigger_recurring_worker(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    count = process_due_recurring_rules(db)
    record_audit(
        db,
        user_id=admin.id,
        actor_role=admin.role,
        action="admin_ran_recurring_worker",
        resource_type="job",
        details=f"processed={count}",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"processed_occurrences": count}
