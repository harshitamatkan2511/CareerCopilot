import json
import time
import anthropic
from backend.config import get_settings
from backend.db.models import Match, Job, Profile

settings = get_settings()

CAREER_COACH_PROMPT = """You are a strategic career coach analysing real job market data.

Below are the top {n} jobs matched for this candidate, with their skill gaps.

Candidate current skills: {profile_skills}

Aggregated missing skills across all jobs:
{skill_gaps_raw}

Tasks:
1. Count how many jobs each missing skill appears in (out of {n}).
2. Estimate learning effort in weeks for each skill.
3. Identify "quick wins" (high frequency, low effort).
4. Create a prioritised learning roadmap.
5. For each roadmap item, suggest 2-3 specific learning resources.

Return ONLY valid JSON, no markdown. Keep roadmap to top 10 items maximum:
{{
  "skill_gaps": [
    {{"skill": "string", "frequency": 12, "learning_weeks": 2}}
  ],
  "learning_roadmap": [
    {{
      "skill": "string",
      "learning_weeks": 2,
      "jobs_unlocked_pct": 75,
      "suggested_resources": ["resource1", "resource2"]
    }}
  ],
  "summary": "one paragraph strategic summary (max 3 sentences)"
}}
"""


async def run_career_coach_agent(user_id: str, top_matches: list[Match], jobs_map: dict, profile: Profile, db) -> dict:
    start = time.time()
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )

    profile_data = json.loads(profile.parsed_json)
    profile_skills = ", ".join(profile_data.get("skills", []))

    skill_counter: dict[str, int] = {}
    for match in top_matches:
        explain = json.loads(match.explainability_json or "{}")
        for item in explain.get("growth", {}).get("missing_skills", []):
            skill = item.get("skill", "")
            if skill:
                skill_counter[skill] = skill_counter.get(skill, 0) + 1

    skill_gaps_raw = "\n".join(
        f"- {skill}: appears in {count} jobs"
        for skill, count in sorted(skill_counter.items(), key=lambda x: -x[1])
    ) or "No significant skill gaps identified."

    message = await client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=4096,
        messages=[{
            "role": "user",
            "content": CAREER_COACH_PROMPT.format(
                n=len(top_matches),
                profile_skills=profile_skills,
                skill_gaps_raw=skill_gaps_raw,
            )
        }],
    )

    token_count = message.usage.input_tokens + message.usage.output_tokens
    text = message.content[0].text
    if "```" in text:
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()

    # Fix truncated JSON by finding the last complete array/object
    try:
        coach_output = json.loads(text)
    except json.JSONDecodeError:
        # Try to salvage by truncating at last complete entry
        for end_char in ["]}", "}\n]", "}\n  ]"]:
            idx = text.rfind(end_char)
            if idx != -1:
                try:
                    coach_output = json.loads(text[:idx + len(end_char)])
                    break
                except json.JSONDecodeError:
                    continue
        else:
            # Last resort: return minimal structure
            coach_output = {
                "skill_gaps": [],
                "learning_roadmap": [],
                "summary": "Career analysis completed but output was too large to parse fully. Re-run to retry.",
            }
    coach_output["top_jobs_analysed"] = len(top_matches)

    duration_ms = int((time.time() - start) * 1000)
    from backend.utils.logger import log_agent_run
    await log_agent_run(
        db=db, agent_name="career_coach_agent",
        input_summary=f"user={user_id}, top {len(top_matches)} jobs",
        output_summary=json.dumps(coach_output),
        duration_ms=duration_ms, token_count=token_count, user_id=user_id,
    )

    return coach_output
