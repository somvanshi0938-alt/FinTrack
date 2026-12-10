"""Pydantic schemas for authentication, users, preferences, and audit logs."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    default_currency: str = Field(default="INR", min_length=3, max_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    default_currency: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    default_currency: Optional[str] = Field(default=None, min_length=3, max_length=8)


class PreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    theme: str
    notify_budget_alerts: bool
    notify_recurring: bool
    notify_anomalies: bool
    notify_goals: bool
    notify_imports: bool
    monthly_report_digest: bool


class PreferenceUpdateRequest(BaseModel):
    theme: Optional[str] = Field(default=None, pattern="^(light|dark)$")
    notify_budget_alerts: Optional[bool] = None
    notify_recurring: Optional[bool] = None
    notify_anomalies: Optional[bool] = None
    notify_goals: Optional[bool] = None
    notify_imports: Optional[bool] = None
    monthly_report_digest: Optional[bool] = None


class AdminUserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = Field(default=None, pattern="^(admin|standard|demo)$")


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: Optional[str]
    actor_role: str
    action: str
    resource_type: str
    resource_id: Optional[str]
    status: str
    details: Optional[str]
    ip_address: Optional[str]
    correlation_id: Optional[str]
    created_at: datetime
