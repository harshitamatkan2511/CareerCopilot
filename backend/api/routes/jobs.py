import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from backend.db.session import get_db
from backend.db.models import User, Job, Match, Application
from backend.schemas.job import JobOut, RankedJobOut
from backend.api.routes.auth import get_current_user

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[RankedJobOut])
async def get_ranked_jobs(
    limit: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Get ignored job IDs for this user
    ignored_result = await db.execute(
        select(Application.job_id).where(
            Application.user_id == current_user.id,
            Application.status == "ignored",
        )
    )
    ignored_ids = {row[0] for row in ignored_result.fetchall()}

    result = await db.execute(
        select(Match, Job)
        .join(Job, Match.job_id == Job.id)
        .where(Match.user_id == current_user.id)
        .order_by(desc(Match.final_score))
        .limit(limit * 2)  # fetch extra to account for filtered ignored
    )
    rows = result.all()

    ranked = []
    for match, job in rows:
        if job.id in ignored_ids:
            continue
        ranked.append(RankedJobOut(
            job=JobOut.model_validate(job),
            match_score=match.match_score,
            growth_score=match.growth_score,
            final_score=match.final_score,
            risk_label=match.risk_label or "Unknown",
            score_breakdown=json.loads(match.score_breakdown_json or "{}"),
            explainability=json.loads(match.explainability_json or "{}"),
        ))
        if len(ranked) >= limit:
            break

    return ranked


@router.get("/{job_id}", response_model=RankedJobOut)
async def get_job_detail(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Match, Job)
        .join(Job, Match.job_id == Job.id)
        .where(Match.user_id == current_user.id, Match.job_id == job_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")

    match, job = row
    return RankedJobOut(
        job=JobOut.model_validate(job),
        match_score=match.match_score,
        growth_score=match.growth_score,
        final_score=match.final_score,
        risk_label=match.risk_label or "Unknown",
        score_breakdown=json.loads(match.score_breakdown_json or "{}"),
        explainability=json.loads(match.explainability_json or "{}"),
    )
