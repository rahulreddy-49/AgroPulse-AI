"""Pydantic contracts for P0.2 authentication, workspace preferences, RBAC, and audit events."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=320)
    password: str = Field(..., min_length=10, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=80)
    accept_consent: bool = Field(True)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=320)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=10, max_length=128)


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=320)


class PublicUserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    account_status: str
    permissions: List[str]
    consent_accepted_at: Optional[str] = None
    last_login_at: Optional[str] = None
    created_at: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    csrf_token: str
    user: PublicUserResponse


class WorkspacePreferencesResponse(BaseModel):
    user_id: str
    theme: str
    preferred_language: str
    default_country_iso2: str
    default_state: str
    default_district: str
    default_market_id: str
    dashboard_layout: str
    updated_at: Optional[str] = None


class WorkspacePreferencesUpdateRequest(BaseModel):
    theme: Optional[str] = None
    preferred_language: Optional[str] = None
    default_country_iso2: Optional[str] = Field(None, max_length=4)
    default_state: Optional[str] = Field(None, max_length=80)
    default_district: Optional[str] = Field(None, max_length=80)
    default_market_id: Optional[str] = Field(None, max_length=80)
    dashboard_layout: Optional[str] = None


class AdminCreateUserRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=320)
    password: str = Field(..., min_length=10, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=80)
    role: str = Field(...)


class AdminUpdateRoleRequest(BaseModel):
    role: str = Field(...)


class AdminUpdateStatusRequest(BaseModel):
    account_status: str = Field(...)


class AuditEventItem(BaseModel):
    id: str
    timestamp: str
    actor_user_id: Optional[str] = None
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    outcome: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    correlation_id: str
