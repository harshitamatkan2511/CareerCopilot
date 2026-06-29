"""
Explainability Engine — pure function, no LLM except for NL recommendation sentence.
"""
import json
import anthropic
from backend.config import get_settings
from backend.db.models import Match, Job, Profile

settings = get_settings()

NL_PROMPT = """Given this job match analysis, write ONE concise recommendation sentence
(under 30 words) that summarises whether the candidate should apply and why.

Match score: {match_score}
Growth score: {growth_score}
Risk label: {risk_label}
Skills matched: {skills_matched}
Skills missing: {skills_missing}

Return only the sentence, no preamble."""


async def build_explainability(match: Match, job: Job, profile: Profile) -> dict:
    profile_data = json.loads(profile.parsed_json)
    profile_skills = set(s.lower() for s in profile_data.get("skills", []))

    jd_text = (job.description or "").lower()
    skills_matched = [s for s in profile_skills if s in jd_text]

    growth_data = json.loads(match.explainability_json or "{}").get("growth", {})
    skills_missing = [
        item["skill"]
        for item in growth_data.get("missing_skills", [])
        if item.get("learnable", True)
    ]

    profile_domains = profile_data.get("domains", [])
    domain_match = any(d.lower() in jd_text for d in profile_domains)

    profile_locations = [l.lower() for l in profile_data.get("preferred_locations", [])]
    job_location = (job.location or "").lower()
    location_match = "remote" in profile_locations or any(l in job_location for l in profile_locations)

    breakdown = json.loads(match.score_breakdown_json or "{}")
    exp_match = breakdown.get("experience_match", 70)
    exp_label = "Direct match" if exp_match >= 80 else "Slight stretch" if exp_match >= 60 else "Significant gap"

    recommendation = ""
    try:
        client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            base_url=settings.anthropic_base_url,
        )
        message = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=80,
            messages=[{
                "role": "user",
                "content": NL_PROMPT.format(
                    match_score=match.match_score,
                    growth_score=match.growth_score,
                    risk_label=match.risk_label,
                    skills_matched=", ".join(skills_matched[:8]),
                    skills_missing=", ".join(skills_missing[:5]),
                )
            }],
        )
        recommendation = message.content[0].text.strip()
    except Exception:
        recommendation = f"{match.risk_label}. Match: {match.match_score:.0f}%, Growth: {match.growth_score:.0f}%."

    return {
        "skills_matched": skills_matched[:10],
        "skills_missing": skills_missing[:8],
        "domain_match": domain_match,
        "location_match": location_match,
        "experience_level": exp_label,
        "recommendation": recommendation,
        "growth": growth_data,
    }
