"""Export all ORM models so Alembic and SQLAlchemy register complete metadata."""

from app.models.user import AuditLog, User, UserPreference, UserSession
from app.models.finance import Account, Tag, Transaction, TransactionCategory, TransactionTag
from app.models.planning import (
    Budget,
    BudgetAlert,
    GoalContribution,
    RecurringOccurrence,
    RecurringRule,
    SavingsGoal,
)
from app.models.intelligence import (
    AnomalyRecord,
    CategorizationFeedback,
    CategorizationModelVersion,
    FinancialForecast,
    ImportJob,
    ImportRecord,
    Notification,
)

__all__ = [
    "User",
    "UserSession",
    "UserPreference",
    "AuditLog",
    "Account",
    "TransactionCategory",
    "Tag",
    "Transaction",
    "TransactionTag",
    "Budget",
    "BudgetAlert",
    "SavingsGoal",
    "GoalContribution",
    "RecurringRule",
    "RecurringOccurrence",
    "ImportJob",
    "ImportRecord",
    "CategorizationModelVersion",
    "CategorizationFeedback",
    "FinancialForecast",
    "AnomalyRecord",
    "Notification",
]
