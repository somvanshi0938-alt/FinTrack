"""Audit logging and system category seeding service."""

from typing import Optional
from sqlalchemy.orm import Session

from app.core.logging_config import correlation_id_ctx
from app.models.finance import TransactionCategory
from app.models.user import AuditLog


SYSTEM_CATEGORIES = [
    ("Food and Dining", "expense", "#F97316"),
    ("Shopping", "expense", "#EC4899"),
    ("Transportation", "expense", "#3B82F6"),
    ("Rent", "expense", "#8B5CF6"),
    ("Utilities", "expense", "#06B6D4"),
    ("Entertainment", "expense", "#F43F5E"),
    ("Healthcare", "expense", "#10B981"),
    ("Education", "expense", "#6366F1"),
    ("Salary", "income", "#059669"),
    ("Investments", "expense", "#0D9488"),
    ("Subscriptions", "expense", "#A855F7"),
    ("Other", "both", "#64748B"),
]


def record_audit(
    db: Session,
    *,
    user_id: Optional[str],
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    status: str = "success",
    details: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        details=details,
        ip_address=ip_address,
        correlation_id=correlation_id_ctx.get("-"),
    )
    db.add(entry)
    return entry


def ensure_system_categories(db: Session) -> None:
    """Idempotently seed standard financial categories."""
    existing = {
        (c.name, c.kind)
        for c in db.query(TransactionCategory).filter(TransactionCategory.is_system.is_(True)).all()
    }
    added = False
    for name, kind, color in SYSTEM_CATEGORIES:
        if (name, kind) not in existing:
            db.add(
                TransactionCategory(
                    user_id=None,
                    name=name,
                    kind=kind,
                    color=color,
                    is_system=True,
                )
            )
            added = True
    if added:
        db.commit()
