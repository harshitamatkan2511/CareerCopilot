import uuid
import time
import httpx
from datetime import datetime
from backend.config import get_settings
from backend.db.models import Job

settings = get_settings()

ADZUNA_BASE = "https://api.adzuna.com/v1/api/jobs"
COUNTRIES = ["in"]
INDIA_LOCATIONS = ["Bangalore", "Mumbai", "Gurgaon", "Hyderabad"]


async def run_job_discovery_agent(
    roles: list[str],
    locations: list[str],
    db,
    results_per_page: int = 50,
) -> list[Job]:
    start = time.time()
    fetched_jobs = []

    async with httpx.AsyncClient(timeout=30.0) as client:
        for role in roles[:6]:  # up to 6 roles
            for location in INDIA_LOCATIONS:
                try:
                    params = {
                        "app_id": settings.adzuna_app_id,
                        "app_key": settings.adzuna_api_key,
                        "results_per_page": results_per_page,
                        "what": role,
                        "where": location,
                        "content-type": "application/json",
                    }
                    response = await client.get(
                        f"{ADZUNA_BASE}/in/search/1",
                        params=params,
                    )
                    response.raise_for_status()
                    data = response.json()

                    for item in data.get("results", []):
                        job = Job(
                            id=str(uuid.uuid4()),
                            title=item.get("title", ""),
                            company=item.get("company", {}).get("display_name", "Unknown"),
                            location=item.get("location", {}).get("display_name", ""),
                            salary_min=item.get("salary_min"),
                            salary_max=item.get("salary_max"),
                            description=item.get("description", ""),
                            source="adzuna",
                            url=item.get("redirect_url", ""),
                            hash="",
                            fetched_at=datetime.utcnow(),
                        )
                        fetched_jobs.append(job)

                except httpx.HTTPError:
                    pass

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db,
        agent_name="job_discovery_agent",
        input_summary=f"roles={roles}, locations={INDIA_LOCATIONS}",
        output_summary=f"Fetched {len(fetched_jobs)} raw jobs",
        duration_ms=duration_ms,
        token_count=0,
    )

    return fetched_jobs
