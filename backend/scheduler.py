import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from backend.config import get_settings
from backend.db.session import AsyncSessionLocal
from backend.db.models import User
from sqlalchemy import select

settings = get_settings()
logger = logging.getLogger(__name__)

_scheduler = AsyncIOScheduler()


async def _run_background_for_all_users():
    from backend.orchestrator.background_graph import run_background_graph

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User))
        users = result.scalars().all()

    for user in users:
        try:
            async with AsyncSessionLocal() as db:
                logger.info(f"Running background graph for user {user.id}")
                await run_background_graph(user_id=user.id, db=db)
                await db.commit()
        except Exception as e:
            logger.error(f"Background graph failed for user {user.id}: {e}")


def start_scheduler():
    _scheduler.add_job(
        _run_background_for_all_users,
        trigger=IntervalTrigger(hours=settings.scheduler_interval_hours),
        id="background_intelligence",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(f"Scheduler started — background graph runs every {settings.scheduler_interval_hours}h")


def shutdown_scheduler():
    _scheduler.shutdown(wait=False)
