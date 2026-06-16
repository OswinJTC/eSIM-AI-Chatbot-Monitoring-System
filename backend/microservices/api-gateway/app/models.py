from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    # plain str instead of EmailStr — the seed accounts use the .test TLD which
    # email-validator (RFC 2606) rejects as a reserved special-use TLD. Format
    # checking is overkill for this prototype anyway; the DB lookup is the
    # source of truth for whether an account exists.
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None


class ChatResponse(BaseModel):
    conversation_id: str
    request_id: str
    strategy: str  # "rag" | "tool" | "chatting"
    answer: str
    citations: list[dict] = []
    tool_calls: list[dict] = []
    latency_ms: int


class TicketCreate(BaseModel):
    subject: str
    description: str
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")


class UserProfile(BaseModel):
    id: str
    email: str
    name: str
    role: str
    avatar_url: Optional[str] = None
    avatar_upload_status: str = "ready"
    avatar_error_message: Optional[str] = None
    created_at: datetime


class UserProfileUpdate(BaseModel):
    email: Optional[str] = None
    name: Optional[str] = None


class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8)


class AdminUserCreate(BaseModel):
    email: str
    name: str
    password: str = Field(..., min_length=8)
    role: str = Field("user", pattern="^(user|admin)$")


class AdminUserUpdate(BaseModel):
    email: Optional[str] = None
    name: Optional[str] = None
    password: Optional[str] = Field(None, min_length=8)
    role: Optional[str] = Field(None, pattern="^(user|admin)$")


class AdminEsimProfileCreate(BaseModel):
    user_id: UUID
    iccid: str
    country: str
    plan_name: str
    data_limit_mb: int
    data_used_mb: int = 0
    activation_status: str = Field("pending", pattern="^(pending|active|expired|suspended)$")
    expired_at: Optional[datetime] = None


class AdminEsimProfileUpdate(BaseModel):
    user_id: Optional[UUID] = None
    iccid: Optional[str] = None
    country: Optional[str] = None
    plan_name: Optional[str] = None
    data_limit_mb: Optional[int] = None
    data_used_mb: Optional[int] = None
    activation_status: Optional[str] = Field(None, pattern="^(pending|active|expired|suspended)$")
    expired_at: Optional[datetime] = None


class AdminOrderCreate(BaseModel):
    user_id: UUID
    plan_name: str
    price: Decimal
    currency: str = "USD"
    payment_status: str = Field("pending", pattern="^(pending|paid|failed|refunded)$")
    created_at: Optional[datetime] = None


class AdminOrderUpdate(BaseModel):
    user_id: Optional[UUID] = None
    plan_name: Optional[str] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    payment_status: Optional[str] = Field(None, pattern="^(pending|paid|failed|refunded)$")
    created_at: Optional[datetime] = None


class AdminEsimProductCreate(BaseModel):
    country: str
    plan_name: str
    data_limit_mb: int
    duration_days: int
    price: Decimal
    currency: str = "USD"
    is_active: bool = True


class AdminEsimProductUpdate(BaseModel):
    country: Optional[str] = None
    plan_name: Optional[str] = None
    data_limit_mb: Optional[int] = None
    duration_days: Optional[int] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    is_active: Optional[bool] = None


class PurchaseRequest(BaseModel):
    product_id: UUID
