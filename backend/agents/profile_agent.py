import uuid
import json
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Profile
from backend.db.chroma import get_profile_collection
from backend.utils.pdf_parser import extract_text_from_pdf
from backend.utils.embeddings import embed_text
from backend.schemas.profile import ParsedProfile

settings = get_settings()

EXTRACTION_PROMPT = """You are a professional resume parser. Today's date is {today}.
Extract structured information from the resume text below.
Return ONLY valid JSON matching the schema exactly.
Do not invent, infer, or embellish any fact not present in the text.
For experience years, calculate the actual duration from start date to end date (or today if "Present").
Round to 1 decimal place (e.g. 1.5 for a year and a half).

Schema:
{{
  "skills": ["list of technical skills"],
  "experience": [{{"role": "...", "company": "...", "years": 1.5, "description": "..."}}],
  "projects": [{{"name": "...", "tech": [], "description": "..."}}],
  "education": [{{"degree": "...", "institution": "...", "year": 2023}}],
  "domains": ["Backend", "AI/ML"],
  "preferred_locations": ["Remote", "NYC"],
  "salary_preference": {{"min": 120000, "max": 160000, "currency": "USD"}}
}}

Resume text:
{resume_text}
"""


async def run_profile_agent(file_bytes: bytes, user_id: str, db) -> Profile:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )

    raw_text = extract_text_from_pdf(file_bytes)
    from datetime import date
    today = date.today().strftime("%B %d, %Y")

    message = await client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(resume_text=raw_text, today=today)}],
    )

    parsed_json = message.content[0].text
    token_count = message.usage.input_tokens + message.usage.output_tokens

    # Extract JSON if wrapped in markdown code block
    if "```" in parsed_json:
        parsed_json = parsed_json.split("```")[1]
        if parsed_json.startswith("json"):
            parsed_json = parsed_json[4:]
        parsed_json = parsed_json.strip()

    # Validate — non-blocking, log warnings but don't crash on minor schema issues
    try:
        ParsedProfile.model_validate_json(parsed_json)
    except Exception as val_err:
        print(f"[profile_agent] Validation warning (non-blocking): {val_err}")
        json.loads(parsed_json)  # Ensure at least valid JSON

    embedding = await embed_text(raw_text)

    collection = get_profile_collection()
    collection.upsert(
        ids=[user_id],
        embeddings=[embedding],
        documents=[raw_text],
        metadatas=[{"user_id": user_id}],
    )

    from sqlalchemy import select
    result = await db.execute(select(Profile).where(Profile.user_id == user_id))
    existing = result.scalar_one_or_none()

    if existing:
        existing.raw_text = raw_text
        existing.parsed_json = parsed_json
        profile = existing
    else:
        profile = Profile(
            id=str(uuid.uuid4()),
            user_id=user_id,
            raw_text=raw_text,
            parsed_json=parsed_json,
        )
        db.add(profile)

    await db.flush()

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db,
        agent_name="profile_agent",
        input_summary=f"PDF upload for user {user_id}, {len(raw_text)} chars",
        output_summary=f"Extracted profile with {len(json.loads(parsed_json).get('skills', []))} skills",
        duration_ms=duration_ms,
        token_count=token_count,
        user_id=user_id,
    )

    return profile
