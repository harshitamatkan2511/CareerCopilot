import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from backend.db.session import get_db
from backend.db.models import User, AgentLog
from backend.api.routes.auth import get_current_user

router = APIRouter(prefix="/career-coach", tags=["career-coach"])


@router.get("")
async def get_career_coach(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Fetch last 10 career coach logs and find the best valid one
    result = await db.execute(
        select(AgentLog)
        .where(
            AgentLog.agent_name == "career_coach_agent",
            AgentLog.user_id == current_user.id,
            AgentLog.status == "success",
        )
        .order_by(desc(AgentLog.created_at))
        .limit(10)
    )
    logs = result.scalars().all()

    if not logs:
        raise HTTPException(
            status_code=404,
            detail="No career coach analysis yet. Upload your resume and wait for the next job discovery cycle.",
        )

    # Find the most recent log with valid non-empty data
    for log in logs:
        try:
            data = json.loads(log.output_summary)
            if data.get("skill_gaps") and len(data["skill_gaps"]) > 0:
                return data
        except (json.JSONDecodeError, TypeError, AttributeError):
            continue

    raise HTTPException(
        status_code=503,
        detail="Career coach data is being processed. Try again shortly.",
    )
