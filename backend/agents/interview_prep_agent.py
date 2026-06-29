import json
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Job, Profile, Match

settings = get_settings()

INTERVIEW_PREP_PROMPT = """You are a senior technical interviewer preparing a candidate for a job interview.

Candidate Profile:
{profile_json}

Job: {job_title} at {company}
Job Description:
{job_description}

Skills to prepare (from gap analysis): {skills_missing}

Generate:
1. 5 technical questions specific to this role (with brief answer guidance)
2. 5 behavioural STAR-format questions
3. 3 questions about the candidate's own listed projects
4. Key weak areas to prepare (based on skill gaps)

Return ONLY valid JSON, no markdown:
{{
  "technical_questions": [
    {{"question": "string", "guidance": "brief answer hint"}}
  ],
  "behavioural_questions": [
    {{"question": "string", "star_hint": "what STAR elements to cover"}}
  ],
  "project_questions": [
    {{"question": "string", "project_referenced": "project name"}}
  ],
  "weak_areas": ["skill1", "skill2"]
}}
"""


async def run_interview_prep_agent(user_id: str, job: Job, profile: Profile, match: Match, db) -> dict:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )

    explain = json.loads(match.explainability_json or "{}")
    skills_missing = ", ".join(explain.get("skills_missing", [])[:6])

    message = await client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": INTERVIEW_PREP_PROMPT.format(
            profile_json=profile.parsed_json,
            job_title=job.title,
            company=job.company,
            job_description=job.description[:2500],
            skills_missing=skills_missing or "None identified",
        )}],
    )

    text = message.content[0].text
    if "```" in text:
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()

    prep_data = json.loads(text)
    token_count = message.usage.input_tokens + message.usage.output_tokens

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db, agent_name="interview_prep_agent",
        input_summary=f"user={user_id}, job={job.id}",
        output_summary=f"Generated {len(prep_data.get('technical_questions', []))} tech Qs",
        duration_ms=duration_ms, token_count=token_count,
        user_id=user_id, job_id=job.id,
    )

    return prep_data
