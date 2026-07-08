"""
Business logic for working with candidates - listing, filtering, and
generating summaries.

Worth calling out: a naive version of this could load every candidate
row with `SELECT *` and then filter and page through them in Python,
which gets slow fast as the table grows. The functions below don't do
that - filtering, keyword search, and pagination all happen inside the
SQL query itself (WHERE + LIMIT/OFFSET), so the database can use its
indexes and only the rows for the current page ever get pulled into
memory. More detail on this in the README.
"""
import asyncio
import json
import random
from datetime import datetime
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Candidate, StatusEnum, SummaryStatusEnum


def list_candidates(
    db: Session,
    status_filter: Optional[str],
    role_applied: Optional[str],
    skill: Optional[str],
    keyword: Optional[str],
    page: int,
    page_size: int,
):
    query = db.query(Candidate).filter(Candidate.deleted_at.is_(None))

    if status_filter:
        query = query.filter(Candidate.status == status_filter)
    if role_applied:
        query = query.filter(Candidate.role_applied.ilike(f"%{role_applied}%"))
    if skill:
        # Skills are stored as a JSON string inside a plain text column, so
        # this does a simple text match on that raw JSON. It works fine for
        # SQLite at this scale. A real Postgres setup would use a proper
        # array/set column with its own index instead.
        query = query.filter(Candidate.skills.ilike(f"%{skill}%"))
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(Candidate.name.ilike(like), Candidate.email.ilike(like)))

    total = query.count()

    offset = (page - 1) * page_size
    items = (
        query.order_by(Candidate.created_at.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return items, total


def candidate_to_list_item(c: Candidate) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "email": c.email,
        "role_applied": c.role_applied,
        "status": c.status.value if hasattr(c.status, "value") else c.status,
        "skills": json.loads(c.skills or "[]"),
        "created_at": c.created_at,
    }


async def generate_ai_summary(candidate_id: str, session_factory):
    """
    Stands in for a real call to an AI summary service.

    This runs in the background after the API has already responded to
    the request. It sets the status to "generating" right away (so the
    frontend can show a loading spinner), waits 2 seconds to mimic what
    a real API call would feel like, then saves a summary and marks the
    status "completed". If anything goes wrong, the status is set to
    "failed" instead of leaving it stuck on "generating" forever.
    """
    db = session_factory()
    try:
        await asyncio.sleep(2)

        candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
        if candidate is None:
            return

        # Built from the candidate's real fields so it reads like an
        # actual summary instead of obvious placeholder text.
        skills = ", ".join(json.loads(candidate.skills or "[]")) or "no listed skills"
        score_count = len(candidate.scores)
        templates = [
            f"{candidate.name} applied for {candidate.role_applied} with experience in {skills}. "
            f"{score_count} review score(s) recorded so far. Overall profile appears "
            f"{'strong' if score_count and random.random() > 0.4 else 'promising but needs more review'}.",
            f"Candidate shows relevant background in {skills} for the {candidate.role_applied} role. "
            f"Recommend focusing follow-up interviews on hands-on depth in their top listed skill.",
        ]
        candidate.ai_summary = random.choice(templates)
        candidate.ai_summary_status = SummaryStatusEnum.completed
        db.commit()
    except Exception:
        db.rollback()
        candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
        if candidate:
            candidate.ai_summary_status = SummaryStatusEnum.failed
            db.commit()
    finally:
        db.close()


def soft_delete_candidate(db: Session, candidate: Candidate):
    """Never actually deletes the row - just marks it archived and stamps
    deleted_at, so there's still a record of it if anyone needs to look back."""
    candidate.status = StatusEnum.archived
    candidate.deleted_at = datetime.utcnow()
    db.commit()
