import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models import Candidate, Score, StatusEnum, SummaryStatusEnum, RoleEnum, User
from app.schemas import (
    CandidateListResponse, CandidateDetail, ScoreCreate, ScoreUpdate, ScoreOut,
    SummaryTriggerResponse, CandidateCreate, CandidateUpdateNotes, CandidateUpdateNotesResponse,
)
from app.auth import get_current_user, require_admin, get_current_user_sse
from app.services.candidate_service import (
    list_candidates, candidate_to_list_item, generate_ai_summary, soft_delete_candidate,
)
from app.events import subscribe, publish

router = APIRouter(prefix="/candidates", tags=["candidates"])


@router.get("", response_model=CandidateListResponse)
def get_candidates(
    status_filter: Optional[str] = Query(None, alias="status"),
    role_applied: Optional[str] = Query(None),
    skill: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, total = list_candidates(db, status_filter, role_applied, skill, keyword, page, page_size)
    return CandidateListResponse(
        items=[candidate_to_list_item(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=CandidateDetail, status_code=status.HTTP_201_CREATED)
def create_candidate(
    payload: CandidateCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    candidate = Candidate(
        name=payload.name,
        email=payload.email,
        role_applied=payload.role_applied,
        skills=json.dumps(payload.skills),
        status=StatusEnum(payload.status) if payload.status else StatusEnum.new,
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return _to_detail(candidate, admin)


def _score_to_out(score: Score) -> ScoreOut:
    """
    Builds the response by hand instead of using a plain model conversion,
    because reviewer_name and reviewer_role aren't actual columns on the
    Score table - they come from the related User (score.reviewer). This
    way whoever's looking at a score sees a real reviewer name instead of
    just a raw user ID.
    """
    reviewer = score.reviewer
    return ScoreOut(
        id=score.id,
        candidate_id=score.candidate_id,
        category=score.category,
        score=score.score,
        reviewer_id=score.reviewer_id,
        reviewer_name=reviewer.name if reviewer and reviewer.name else (reviewer.email if reviewer else "Unknown"),
        reviewer_role=reviewer.role.value if reviewer and hasattr(reviewer.role, "value") else (reviewer.role if reviewer else "unknown"),
        note=score.note,
        created_at=score.created_at,
    )


def _to_detail(candidate: Candidate, current_user: User) -> CandidateDetail:
    is_admin = current_user.role == RoleEnum.admin
    visible_scores = candidate.scores if is_admin else [
        s for s in candidate.scores if s.reviewer_id == current_user.id
    ]
    return CandidateDetail(
        id=candidate.id,
        name=candidate.name,
        email=candidate.email,
        role_applied=candidate.role_applied,
        status=candidate.status.value if hasattr(candidate.status, "value") else candidate.status,
        skills=json.loads(candidate.skills or "[]"),
        created_at=candidate.created_at,
        scores=[_score_to_out(s) for s in visible_scores],
        ai_summary=candidate.ai_summary,
        ai_summary_status=candidate.ai_summary_status.value
        if hasattr(candidate.ai_summary_status, "value") else candidate.ai_summary_status,
        internal_notes=candidate.internal_notes if is_admin else None,
    )


def _get_active_candidate_or_404(db: Session, candidate_id: str) -> Candidate:
    candidate = db.query(Candidate).filter(
        Candidate.id == candidate_id, Candidate.deleted_at.is_(None)
    ).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return candidate


def _get_owned_score_or_404(db: Session, candidate_id: str, score_id: str, current_user: User) -> Score:
    """
    Looks up a score under a specific candidate, then checks who's allowed
    to touch it: admins can edit or delete any score, reviewers can only
    touch their own. If a reviewer tries poking at someone else's score,
    they get a plain 404 (not a 403) - same as if the score didn't exist
    at all - so they can't tell the difference between "not yours" and
    "doesn't exist".
    """
    score = db.query(Score).filter(Score.id == score_id, Score.candidate_id == candidate_id).first()
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    if current_user.role != RoleEnum.admin and score.reviewer_id != current_user.id:
        raise HTTPException(status_code=404, detail="Score not found")
    return score


@router.get("/{candidate_id}", response_model=CandidateDetail)
def get_candidate(
    candidate_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    candidate = _get_active_candidate_or_404(db, candidate_id)
    return _to_detail(candidate, current_user)


@router.post("/{candidate_id}/scores", response_model=ScoreOut, status_code=status.HTTP_201_CREATED)
def submit_score(
    candidate_id: str,
    payload: ScoreCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    candidate = _get_active_candidate_or_404(db, candidate_id)

    score = Score(
        candidate_id=candidate.id,
        category=payload.category,
        score=payload.score,
        reviewer_id=current_user.id,
        note=payload.note,
    )
    db.add(score)
    if candidate.status == StatusEnum.new:
        candidate.status = StatusEnum.reviewed
    db.commit()
    db.refresh(score)

    publish(candidate_id, {
        "type": "score_created",
        "candidate_id": candidate_id,
        "category": score.category,
        "score": score.score,
        "reviewer_id": score.reviewer_id,
    })

    return _score_to_out(score)


@router.patch("/{candidate_id}/scores/{score_id}", response_model=ScoreOut)
def update_score(
    candidate_id: str,
    score_id: str,
    payload: ScoreUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Edits a score. Reviewers can only edit their own scores (checked in
    _get_owned_score_or_404); admins can edit any score. Only the fields
    that are actually sent get changed - this is a PATCH, not a full
    replace, so anything left out keeps its current value.
    """
    _get_active_candidate_or_404(db, candidate_id)  # 404 right away if the candidate is missing or archived
    score = _get_owned_score_or_404(db, candidate_id, score_id, current_user)

    if payload.category is not None:
        score.category = payload.category
    if payload.score is not None:
        score.score = payload.score
    if payload.note is not None:
        score.note = payload.note

    db.commit()
    db.refresh(score)

    publish(candidate_id, {
        "type": "score_updated",
        "candidate_id": candidate_id,
        "score_id": score.id,
        "category": score.category,
        "score": score.score,
        "reviewer_id": score.reviewer_id,
    })

    return _score_to_out(score)


@router.delete("/{candidate_id}/scores/{score_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_score(
    candidate_id: str,
    score_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Deletes a score. Reviewers can only delete their own scores; admins
    can delete any. Scores are hard-deleted here (unlike candidates,
    which are only ever soft-deleted) because a score is just one
    reviewer's data point that they're correcting or retracting, not the
    candidate's record itself. The "never really delete it" rule only
    applies to candidates.
    """
    _get_active_candidate_or_404(db, candidate_id)
    score = _get_owned_score_or_404(db, candidate_id, score_id, current_user)

    db.delete(score)
    db.commit()

    publish(candidate_id, {
        "type": "score_deleted",
        "candidate_id": candidate_id,
        "score_id": score_id,
    })

    return None


@router.post("/{candidate_id}/summary", response_model=SummaryTriggerResponse)
def trigger_summary(
    candidate_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    candidate = _get_active_candidate_or_404(db, candidate_id)

    candidate.ai_summary_status = SummaryStatusEnum.generating
    candidate.ai_summary = None
    db.commit()

    # Fire-and-forget: the response goes back right away with
    # status=generating, and the actual "summary generation" work runs
    # after that. The frontend checks back by polling GET /candidates/{id}
    # until the summary shows up.
    background_tasks.add_task(generate_ai_summary, candidate_id, SessionLocal)

    return SummaryTriggerResponse(
        ai_summary_status=SummaryStatusEnum.generating.value,
        message="Summary generation started",
    )


@router.patch("/{candidate_id}/notes", response_model=CandidateUpdateNotesResponse)
def update_internal_notes(
    candidate_id: str,
    payload: CandidateUpdateNotes,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Admin only. Reviewers never get this far - require_admin returns a
    403 before the function body even runs - and internal_notes is also
    left out of the candidate detail response for anyone who isn't an
    admin, on every read as well.
    """
    candidate = _get_active_candidate_or_404(db, candidate_id)
    candidate.internal_notes = payload.internal_notes
    db.commit()
    return CandidateUpdateNotesResponse(internal_notes=candidate.internal_notes)


@router.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_candidate(
    candidate_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    candidate = _get_active_candidate_or_404(db, candidate_id)
    soft_delete_candidate(db, candidate)
    return None


@router.get("/{candidate_id}/stream")
async def stream_candidate_scores(candidate_id: str, current_user: User = Depends(get_current_user_sse)):
    """
    Streams score updates to the browser in real time using
    server-sent events. Handy for an admin watching a candidate page
    while reviewers are actively scoring - they'll see a
    `score_created` event show up as soon as a score is saved, no
    page refresh needed.
    """
    queue = subscribe(candidate_id)

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        except asyncio.CancelledError:
            pass

    return StreamingResponse(event_generator(), media_type="text/event-stream")
