import uuid
import time
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from backend.db.models import AgentLog


async def log_agent_run(
    db: AsyncSession,
    agent_name: str,
    input_summary: str,
    output_summary: str,
    duration_ms: int,
    token_count: int,
    status: str = "success",
    user_id: str | None = None,
    job_id: str | None = None,
) -> None:
    entry = AgentLog(
        id=str(uuid.uuid4()),
        agent_name=agent_name,
        user_id=user_id,
        job_id=job_id,
        input_summary=input_summary[:500],
        output_summary=output_summary[:50000],  # career coach stores full JSON here
        duration_ms=duration_ms,
        token_count=token_count,
        status=status,
        created_at=datetime.utcnow(),
    )
    db.add(entry)
    await db.flush()
