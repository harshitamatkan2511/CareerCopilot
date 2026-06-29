import json
import re
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Job, Profile, Match

settings = get_settings()

COVER_LETTER_PROMPT = """You are an expert cover letter writer who specialises in concise, high-impact letters.

RULES:
1. Maximum 200 words — short, crisp, to the point.
2. 3 paragraphs only:
   - Para 1 (2 sentences): Who you are + why THIS specific company/role excites you.
   - Para 2 (3 sentences): Your strongest 2 relevant achievements from your actual profile, with specific outcomes.
   - Para 3 (1 sentence): Clear call to action.
3. Reference the company name and role title specifically.
4. Mirror 2-3 keywords from the job description naturally.
5. Use ONLY facts from the candidate profile — no fabrication.
6. Tone: confident, professional, human — not generic or robotic.
7. No "I am writing to apply..." openings. Start with impact.

Candidate Profile:
{profile_json}

Role: {job_title} at {company}
Job Description (key requirements):
{job_description}

Top matched skills: {skills_matched}
Recommendation context: {recommendation}

Output the cover letter text only. Include proper greeting and sign-off.
"""


async def run_cover_letter_agent(user_id: str, job: Job, profile: Profile, match: Match, db) -> str:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )

    explain = json.loads(match.explainability_json or "{}")
    skills_matched = ", ".join(explain.get("skills_matched", [])[:8])
    recommendation = explain.get("recommendation", "Strong candidate.")

    message = await client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": COVER_LETTER_PROMPT.format(
            profile_json=profile.parsed_json,
            job_title=job.title,
            company=job.company,
            job_description=job.description[:2500],
            skills_matched=skills_matched,
            recommendation=recommendation,
        )}],
    )

    cover_letter = message.content[0].text.strip()

    # Replace placeholder name with real name from raw resume
    raw_text = profile.raw_text or ""
    lines = [l.strip() for l in raw_text.split('\n') if l.strip()]
    real_name = next(
        (l for l in lines[:5]
         if len(l.split()) in [2, 3] and l[0].isupper()
         and not any(c in l for c in ['@', '|', '+', 'http'])),
        ""
    )
    if real_name:
        cover_letter = re.sub(r'\[(?:Candidate|Your) Name\]', real_name, cover_letter)
    token_count = message.usage.input_tokens + message.usage.output_tokens

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db, agent_name="cover_letter_agent",
        input_summary=f"user={user_id}, job={job.id}",
        output_summary=f"Cover letter {len(cover_letter)} chars",
        duration_ms=duration_ms, token_count=token_count,
        user_id=user_id, job_id=job.id,
    )

    return cover_letter
