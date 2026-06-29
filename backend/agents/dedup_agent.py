import hashlib
import time
from sqlalchemy import select
from backend.db.models import Job


def _job_hash(title: str, company: str, location: str) -> str:
    key = f"{title.lower()}|{company.lower()}|{location.lower()}"
    return hashlib.md5(key.encode()).hexdigest()


async def run_dedup_agent(raw_jobs: list[Job], db) -> list[Job]:
    start = time.time()

    result = await db.execute(select(Job.hash))
    existing_hashes = {row[0] for row in result.fetchall()}

    new_jobs = []
    for job in raw_jobs:
        h = _job_hash(job.title, job.company, job.location or "")
        if h in existing_hashes:
            continue
        job.hash = h
        existing_hashes.add(h)
        new_jobs.append(job)

    if new_jobs:
        # Save to SQLite first — embeddings are best-effort
        for job in new_jobs:
            db.add(job)
        await db.flush()

        # Embed in chunks of 50 to avoid memory issues
        try:
            from backend.utils.embeddings import embed_texts
            from backend.db.chroma import get_job_collection
            collection = get_job_collection()
            chunk_size = 50
            for i in range(0, len(new_jobs), chunk_size):
                chunk = new_jobs[i:i + chunk_size]
                texts = [f"{j.title} {j.company} {j.description[:300]}" for j in chunk]
                embeddings = await embed_texts(texts)
                collection.upsert(
                    ids=[j.id for j in chunk],
                    embeddings=embeddings,
                    documents=texts,
                    metadatas=[{"title": j.title, "company": j.company} for j in chunk],
                )
        except Exception as e:
            print(f"[dedup] ChromaDB embedding failed (jobs still saved): {e}")

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db,
        agent_name="dedup_agent",
        input_summary=f"{len(raw_jobs)} raw jobs",
        output_summary=f"{len(new_jobs)} new unique jobs added",
        duration_ms=duration_ms,
        token_count=0,
    )

    return new_jobs
