from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# ---------- Auth ----------

class RegisterRequest(BaseModel):
    """What a new sign-up sends. There's no `role` field on purpose - the
    role is always set to `reviewer` on the server side (see routers/auth.py),
    so there's nothing here a client could send to change that."""
    email: EmailStr
    password: str = Field(min_length=8)
    name: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    email: str
    user_id: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    role: str


# ---------- Candidates ----------

class CandidateCreate(BaseModel):
    name: str
    email: EmailStr
    role_applied: str
    skills: List[str] = []
    status: Optional[str] = "new"


class CandidateUpdateNotes(BaseModel):
    internal_notes: str


class CandidateUpdateNotesResponse(BaseModel):
    internal_notes: str


class ScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    candidate_id: str
    category: str
    score: int
    reviewer_id: str
    reviewer_name: str
    reviewer_role: str
    note: Optional[str] = None
    created_at: datetime


class CandidateListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    email: str
    role_applied: str
    status: str
    skills: List[str]
    created_at: datetime


class CandidateListResponse(BaseModel):
    items: List[CandidateListItem]
    total: int
    page: int
    page_size: int


class CandidateDetail(BaseModel):
    id: str
    name: str
    email: str
    role_applied: str
    status: str
    skills: List[str]
    created_at: datetime
    scores: List[ScoreOut]
    ai_summary: Optional[str] = None
    ai_summary_status: str
    internal_notes: Optional[str] = None  # only populated for admins


# ---------- Scores ----------

class ScoreCreate(BaseModel):
    category: str
    score: int = Field(ge=1, le=5)
    note: Optional[str] = None


class ScoreUpdate(BaseModel):
    """Every field is optional since a PATCH only needs to send what's actually changing."""
    category: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=1, le=5)
    note: Optional[str] = None


# ---------- Summary ----------

class SummaryTriggerResponse(BaseModel):
    ai_summary_status: str
    message: str
