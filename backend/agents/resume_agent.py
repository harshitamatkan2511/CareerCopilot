import re
import json
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Job, Profile

settings = get_settings()

def _strip_markdown(text: str) -> str:
    text = re.sub(r'^#{1,6}\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    text = re.sub(r'\*(.*?)\*', r'\1', text)
    text = re.sub(r'^---+$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*[-–]\s', '- ', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _extract_name_from_raw(raw_text: str) -> str:
    lines = [l.strip() for l in raw_text.split('\n') if l.strip()]
    for line in lines[:5]:
        if (len(line.split()) in [2, 3]
                and not any(c in line for c in ['@', '|', '+', 'http'])
                and line[0].isupper()):
            return line
    return ""


RESUME_PROMPT = """You are an expert ATS-optimised resume writer.

STRICT RULES:
1. Use ONLY facts from the source profile and original resume — no fabrication.
2. Extract the candidate's actual name, email, phone, and LinkedIn from the original resume text provided.
3. Output must fit ONE page (under 600 words total).
4. Must be ATS-friendly — standard section headers, no markdown symbols (#, **, --), no tables.
5. Mirror keywords from the job description naturally throughout.
6. Use strong past-tense action verbs for experience bullets.
7. Do NOT use placeholder text like [Your Name] or [Your Email] — use the real data from the resume.

FORMAT (plain text, no markdown):

CANDIDATE NAME (from original resume)
Email | Phone | LinkedIn

PROFESSIONAL SUMMARY
2-3 sentences tailored to this specific role.

SKILLS
Comma-separated technical skills most relevant to this job (from profile only).

EXPERIENCE
Job Title | Company | Start Date - End Date
- Bullet 1 (action verb + impact)
- Bullet 2

PROJECTS
Project Name | Tech Stack
- One-line outcome

EDUCATION
Degree | Institution | Year | GPA

CERTIFICATIONS
List certifications (if any)

Original Resume Text (extract real contact info from here):
{raw_resume_text}

Structured Profile Data:
{profile_json}

Target Job Description:
{job_description}

Output the resume in plain text. No #, **, or markdown. Use the actual candidate name and contact details.
"""

REVISION_PROMPT = """You previously generated a resume that contained the following validation flags:

{flags}

These items appear in the generated resume but are NOT present in the source profile.
Revise the resume to remove all flagged content while preserving all valid content.

Original generated resume:
{resume_draft}

Source Profile (ground truth):
{profile_json}

Output the corrected resume only.
"""

VALIDATION_PROMPT = """You are a resume validation auditor.

Compare the generated resume against the source profile.
Identify any skill, technology, achievement, or fact in the resume that is NOT
present in the source profile (invented or embellished content).

Source Profile:
{profile_json}

Generated Resume:
{resume}

Return ONLY valid JSON, no markdown:
{{
  "flags": ["list of specific invented/embellished items found"],
  "clean": true
}}
"""


async def run_resume_agent(user_id: str, job: Job, profile: Profile, db, max_retries: int = 2) -> tuple[str, list[str]]:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )
    profile_json = profile.parsed_json
    profile_data = json.loads(profile_json)
    raw_text = profile.raw_text or ""
    total_tokens = 0

    message = await client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": RESUME_PROMPT.format(
            profile_json=profile_json,
            raw_resume_text=raw_text[:2000],
            job_description=job.description[:3000],
        )}],
    )
    total_tokens += message.usage.input_tokens + message.usage.output_tokens
    resume_draft = _strip_markdown(message.content[0].text)

    # Replace any remaining placeholder name with the real one
    real_name = _extract_name_from_raw(raw_text)
    if real_name:
        resume_draft = re.sub(r'\[(?:Candidate|Your) Name\]', real_name, resume_draft)
        resume_draft = re.sub(r'\[(?:Your )?(?:Email|Phone|LinkedIn)[^\]]*\]', '', resume_draft)

    all_flags: list[str] = []

    for attempt in range(max_retries):
        val_message = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            messages=[{"role": "user", "content": VALIDATION_PROMPT.format(
                profile_json=profile_json,
                resume=resume_draft,
            )}],
        )
        total_tokens += val_message.usage.input_tokens + val_message.usage.output_tokens
        text = val_message.content[0].text
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        val_data = json.loads(text)
        flags = val_data.get("flags", [])
        all_flags.extend(flags)

        if val_data.get("clean", True) or not flags:
            break

        revision = await client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=4096,
            messages=[{"role": "user", "content": REVISION_PROMPT.format(
                flags="\n".join(f"- {f}" for f in flags),
                resume_draft=resume_draft,
                profile_json=profile_json,
            )}],
        )
        total_tokens += revision.usage.input_tokens + revision.usage.output_tokens
        resume_draft = revision.content[0].text

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db, agent_name="resume_agent",
        input_summary=f"user={user_id}, job={job.id}",
        output_summary=f"Resume generated, {len(all_flags)} validation flags",
        duration_ms=duration_ms, token_count=total_tokens,
        user_id=user_id, job_id=job.id,
    )

    return resume_draft, list(set(all_flags))
