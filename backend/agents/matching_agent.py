import uuid
import json
import time
from sqlalchemy import select
from backend.db.models import Job, Profile, Match
from backend.db.chroma import get_profile_collection, get_job_collection
from backend.utils.scoring import compute_match_score, assign_risk_label


async def run_matching_agent(
    user_id: str,
    jobs: list[Job],
    db,
) -> list[Match]:
    start = time.time()

    if not jobs:
        return []

    # Get profile embedding from ChromaDB
    profile_collection = get_profile_collection()
    profile_result = profile_collection.get(ids=[user_id], include=["embeddings", "documents"])

    embeddings = profile_result.get("embeddings")
    profile_embedding = None
    if embeddings is not None and len(embeddings) > 0:
        profile_embedding = embeddings[0]

    # Get profile parsed data
    result = await db.execute(select(Profile).where(Profile.user_id == user_id))
    profile = result.scalar_one_or_none()
    if not profile:
        return []

    profile_data = json.loads(profile.parsed_json)
    profile_skills = set(s.lower() for s in profile_data.get("skills", []))
    profile_domains = set(d.lower() for d in profile_data.get("domains", []))
    profile_locations = set(l.lower() for l in profile_data.get("preferred_locations", []))

    # Query ChromaDB for job similarities — only if profile embedding exists
    similarity_map = {}
    if profile_embedding is not None:
        try:
            job_collection = get_job_collection()
            query_result = job_collection.query(
                query_embeddings=[profile_embedding],
                n_results=min(len(jobs), 100),
                include=["distances"],
            )
            if query_result["ids"] and query_result["ids"][0]:
                for jid, dist in zip(query_result["ids"][0], query_result["distances"][0]):
                    similarity_map[jid] = max(0.0, 1.0 - dist)
        except Exception:
            pass  # fall back to keyword-only matching

    matches = []
    for job in jobs:
        jd_text = (job.description or "").lower()

        # Skills match: how many profile skills appear in the JD,
        # normalised by JD complexity (cap at profile size) — not total profile
        skills_in_jd = [s for s in profile_skills if s in jd_text]
        # Use a smarter denominator: expected ~8-12 skills per JD
        expected_skills = min(len(profile_skills), 12)
        skills_match = min(100.0, (len(skills_in_jd) / max(1, expected_skills)) * 100)

        # Projects alignment: use cosine similarity as proxy
        cosine_sim = similarity_map.get(job.id, 0.5)
        projects_alignment = cosine_sim * 100

        # Domain match
        domain_hits = sum(1 for d in profile_domains if d in jd_text)
        domain_match = min(100.0, (domain_hits / max(1, len(profile_domains))) * 150)  # boost domain signal

        # Experience level match
        experience_match = 70.0

        # Location match — India cities
        job_loc = (job.location or "").lower()
        india_cities = ["bangalore", "mumbai", "gurgaon", "hyderabad", "delhi", "pune", "chennai"]
        location_match = 90.0 if any(c in job_loc for c in india_cities) else 50.0

        match_score = compute_match_score(
            skills_match, projects_alignment, domain_match, experience_match, location_match
        )

        score_breakdown = {
            "skills_match": round(skills_match, 1),
            "projects_alignment": round(projects_alignment, 1),
            "domain_match": round(domain_match, 1),
            "experience_match": round(experience_match, 1),
            "location_match": round(location_match, 1),
        }

        match = Match(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_id=job.id,
            match_score=round(match_score, 1),
            growth_score=0.0,  # filled by Growth Agent next
            final_score=0.0,   # filled by Ranking Engine
            risk_label="Pending",
            score_breakdown_json=json.dumps(score_breakdown),
            explainability_json="{}",
        )
        db.add(match)
        matches.append(match)

    await db.flush()

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db,
        agent_name="matching_agent",
        input_summary=f"user={user_id}, {len(jobs)} jobs",
        output_summary=f"Scored {len(matches)} matches",
        duration_ms=duration_ms,
        token_count=0,
        user_id=user_id,
    )

    return matches
