"""
Database table definitions.

Three tables: User (for login), Candidate, and Score (a reviewer's
rating for a candidate on one category).

Indexes are added on the columns that get filtered or looked up a lot:
candidates.status, candidates.role_applied, scores.candidate_id, and
users.email (used every time someone logs in).
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, Integer, Text, DateTime, ForeignKey, Enum, Index
)
from sqlalchemy.orm import relationship

from app.database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


class RoleEnum(str, enum.Enum):
    reviewer = "reviewer"
    admin = "admin"


class StatusEnum(str, enum.Enum):
    new = "new"
    reviewed = "reviewed"
    hired = "hired"
    rejected = "rejected"
    archived = "archived"  # what a soft-deleted candidate ends up as


class SummaryStatusEnum(str, enum.Enum):
    none = "none"
    generating = "generating"
    completed = "completed"
    failed = "failed"


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_uuid)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False, default="")
    hashed_password = Column(String, nullable=False)
    role = Column(Enum(RoleEnum), nullable=False, default=RoleEnum.reviewer)
    created_at = Column(DateTime, default=datetime.utcnow)


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    role_applied = Column(String, nullable=False, index=True)
    status = Column(Enum(StatusEnum), nullable=False, default=StatusEnum.new, index=True)
    skills = Column(Text, nullable=False, default="[]")  # stored as a JSON string, e.g. '["Python", "SQL"]'
    internal_notes = Column(Text, nullable=True)  # only shown to admins
    ai_summary = Column(Text, nullable=True)
    ai_summary_status = Column(Enum(SummaryStatusEnum), nullable=False, default=SummaryStatusEnum.none)
    created_at = Column(DateTime, default=datetime.utcnow)
    deleted_at = Column(DateTime, nullable=True)  # set once a candidate is archived (soft-deleted)

    scores = relationship("Score", back_populates="candidate", cascade="all, delete-orphan")


class Score(Base):
    __tablename__ = "scores"

    id = Column(String, primary_key=True, default=gen_uuid)
    candidate_id = Column(String, ForeignKey("candidates.id"), nullable=False, index=True)
    category = Column(String, nullable=False)
    score = Column(Integer, nullable=False)  # 1 to 5, checked in the schema layer
    reviewer_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    candidate = relationship("Candidate", back_populates="scores")
    reviewer = relationship("User")


# Combined index: most candidate list queries filter by status and role_applied at the same time.
Index("ix_candidates_status_role", Candidate.status, Candidate.role_applied)
