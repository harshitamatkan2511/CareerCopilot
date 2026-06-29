from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from backend.db.session import get_db
from backend.db.models import User, AgentLog
from backend.api.routes.auth import get_current_user

router = APIRouter(prefix="/agent-logs", tags=["observability"])


@router.get("")
async def get_agent_logs(
    limit: int = 200,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AgentLog)
        .where(AgentLog.user_id == current_user.id)
        .order_by(desc(AgentLog.created_at))
        .limit(limit)
    )
    logs = result.scalars().all()
    return [
        {
            "id": log.id,
            "agent_name": log.agent_name,
            "status": log.status,
            "duration_ms": log.duration_ms or 0,
            "token_count": log.token_count or 0,
            "input_summary": (log.input_summary or "")[:120],
            "output_summary": (log.output_summary or "")[:120],
            "created_at": log.created_at.isoformat() if log.created_at else "",
        }
        for log in logs
    ]
