import json
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Match, Job, Profile
from backend.utils.scoring import assign_risk_label

settings = get_settings()

GROWTH_BATCH_PROMPT = """You are a career growth analyst. Analyse these {n} jobs for a candidate.

Candidate skills: {profile_skills}

Jobs to analyse:
{jobs_text}

For each job, return a JSON array (one entry per job in the same order):
[
  {{
    "job_index": 0,
    "missing_skills": [{{"skill": "string", "learnable": true, "learning_weeks": 2, "transferable_overlap": 60}}],
    "market_demand": 75,
    "growth_score": 82,
    "learning_summary": "one sentence"
  }}
]

Return ONLY the JSON array, no markdown, no explanation.
"""


async def run_growth_agent(
    user_id: str,
    matches: list[Match],
    profile: Profile,
    jobs_map: dict,
    db,
) -> list[Match]:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )

    profile_data = json.loads(profile.parsed_json)
    profile_skills = ", ".join(profile_data.get("skills", []))
    total_tokens = 0

    # Filter matches that have a job in the map
    valid = [(i, m) for i, m in enumerate(matches) if jobs_map.get(m.job_id)]

    if not valid:
        return matches

    # Build batch — send up to 10 jobs per Claude call to stay within token limits
    batch_size = 10
    for batch_start in range(0, len(valid), batch_size):
        batch = valid[batch_start:batch_start + batch_size]

        jobs_text = "\n\n".join(
            f"Job {i}: {jobs_map[m.job_id].title} at {jobs_map[m.job_id].company}\n"
            f"Description: {jobs_map[m.job_id].description[:800]}"
            for i, m in batch
        )

        try:
            message = await client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=2048,
                messages=[{
                    "role": "user",
                    "content": GROWTH_BATCH_PROMPT.format(
                        n=len(batch),
                        profile_skills=profile_skills,
                        jobs_text=jobs_text,
                    )
                }],
            )
            total_tokens += message.usage.input_tokens + message.usage.output_tokens
            text = message.content[0].text.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()

            results = json.loads(text)

            for entry in results:
                idx = entry.get("job_index", 0)
                if idx >= len(batch):
                    continue
                _, match = batch[idx]
                growth_score = float(entry.get("growth_score", 50))
                match.growth_score = round(growth_score, 1)
                match.risk_label = assign_risk_label(match.match_score, growth_score)
                existing = json.loads(match.explainability_json or "{}")
                existing["growth"] = entry
                match.explainability_json = json.dumps(existing)

        except Exception as e:
            # On failure, set neutral growth scores for this batch
            for _, match in batch:
                match.growth_score = 50.0
                match.risk_label = assign_risk_label(match.match_score, 50.0)

    await db.flush()

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db,
        agent_name="growth_agent",
        input_summary=f"user={user_id}, {len(matches)} matches, batched by {batch_size}",
        output_summary="Batch growth scores computed",
        duration_ms=duration_ms,
        token_count=total_tokens,
        user_id=user_id,
    )

    return matches
