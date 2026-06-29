"""
Background Intelligence Graph — runs every 4 hours via APScheduler.
Flow: Job Discovery → Dedup → Matching → Growth → Explainability → Ranking → Career Coach
"""

import json
from typing import TypedDict
from langgraph.graph import StateGraph, END
from sqlalchemy import select
from backend.db.models import Job, Profile, Match
from backend.agents.job_discovery_agent import run_job_discovery_agent
from backend.agents.dedup_agent import run_dedup_agent
from backend.agents.matching_agent import run_matching_agent
from backend.agents.growth_agent import run_growth_agent
from backend.agents.explainability_engine import build_explainability
from backend.agents.ranking_engine import run_ranking_engine
from backend.agents.career_coach_agent import run_career_coach_agent
from backend.utils.scoring import assign_risk_label


class BackgroundState(TypedDict):
    user_id: str
    jobs_fetched: list
    jobs_deduped: list
    matches: list
    growth_scores: list
    explanations: list
    ranked_jobs: list
    career_coach_output: dict
    new_jobs_added: bool
    db: object
    # Internal pipeline objects passed between nodes
    _raw_jobs: list
    _new_jobs: list
    _matches: list
    _ranked_matches: list


async def job_discovery_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    result = await db.execute(select(Profile).where(Profile.user_id == state["user_id"]))
    profile = result.scalar_one_or_none()
    if not profile:
        return {**state, "jobs_fetched": [], "new_jobs_added": False}

    profile_data = json.loads(profile.parsed_json)
    domains = profile_data.get("domains", [])
    skills = [s.lower() for s in profile_data.get("skills", [])]

    # Auto-detect profile type from skills to pick appropriate job roles
    design_keywords = {"figma", "adobe xd", "sketch", "wireframe", "prototype", "ux", "ui design", "photoshop", "illustrator", "canva"}
    data_keywords = {"machine learning", "data science", "tensorflow", "pytorch", "scikit", "pandas", "numpy", "nlp", "bert"}
    dev_keywords = {"react", "node", "javascript", "typescript", "django", "spring", "angular", "vue"}

    design_score = sum(1 for s in skills if any(k in s for k in design_keywords))
    data_score = sum(1 for s in skills if any(k in s for k in data_keywords))
    dev_score = sum(1 for s in skills if any(k in s for k in dev_keywords))

    if design_score >= 2:
        roles = ["UI UX Designer", "Product Designer", "UX Designer", "UI Designer", "Figma Designer", "Visual Designer"]
    elif data_score >= 2:
        roles = ["Data Scientist", "Machine Learning Engineer", "AI Engineer", "Data Analyst", "Business Analyst", "Product Analyst"]
    elif dev_score >= 2:
        roles = ["Backend Engineer", "Full Stack Developer", "Software Engineer", "Python Developer", "Frontend Developer"]
    else:
        roles = ["Data Scientist", "Machine Learning Engineer", "AI Engineer", "Data Analyst", "Business Analyst", "Product Analyst"]

    # Fallback to Remote + India if no locations set
    locations = profile_data.get("preferred_locations", []) or ["Remote", "India"]
    locations = locations[:2]

    raw_jobs = await run_job_discovery_agent(roles=roles, locations=locations, db=db)
    return {**state, "jobs_fetched": [j.id for j in raw_jobs], "_raw_jobs": raw_jobs}


async def dedup_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    raw_jobs = state.get("_raw_jobs", [])
    new_jobs = await run_dedup_agent(raw_jobs=raw_jobs, db=db)
    return {**state, "jobs_deduped": [j.id for j in new_jobs], "_new_jobs": new_jobs,
            "new_jobs_added": len(new_jobs) > 0}


async def matching_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    new_jobs = state.get("_new_jobs", [])

    # Also match existing jobs that have never been matched for this user
    from sqlalchemy import select, not_, exists
    from backend.db.models import Match
    already_matched = select(Match.job_id).where(Match.user_id == state["user_id"])
    unmatched_result = await db.execute(
        select(Job).where(Job.id.not_in(already_matched)).limit(100)
    )
    existing_unmatched = unmatched_result.scalars().all()

    all_jobs = list({j.id: j for j in new_jobs + existing_unmatched}.values())
    if not all_jobs:
        return {**state, "matches": [], "_matches": []}

    matches = await run_matching_agent(
        user_id=state["user_id"],
        jobs=all_jobs,
        db=db,
    )
    return {**state, "matches": [m.id for m in matches], "_matches": matches, "_new_jobs": all_jobs}


async def growth_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    matches = state.get("_matches", [])
    if not matches:
        return state

    result = await db.execute(select(Profile).where(Profile.user_id == state["user_id"]))
    profile = result.scalar_one_or_none()

    all_jobs = state.get("_new_jobs", [])
    if not all_jobs:
        job_ids = [m.job_id for m in matches]
        jobs_result = await db.execute(select(Job).where(Job.id.in_(job_ids)))
        all_jobs = jobs_result.scalars().all()

    jobs_map = {j.id: j for j in all_jobs}

    # Only run expensive Claude calls on top 30 by match score — saves ~10min
    top_matches = sorted(matches, key=lambda m: m.match_score, reverse=True)[:30]
    rest = matches[30:]
    for m in rest:
        m.growth_score = 50.0
        m.risk_label = assign_risk_label(m.match_score, 50.0)

    updated = await run_growth_agent(
        user_id=state["user_id"],
        matches=top_matches,
        profile=profile,
        jobs_map=jobs_map,
        db=db,
    )
    await db.flush()
    return {**state, "_matches": updated + rest}


async def explainability_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    matches = state.get("_matches", [])

    result = await db.execute(select(Profile).where(Profile.user_id == state["user_id"]))
    profile = result.scalar_one_or_none()
    if not profile:
        return state

    all_jobs = state.get("_new_jobs", [])
    if not all_jobs:
        job_ids = [m.job_id for m in matches]
        jobs_result = await db.execute(select(Job).where(Job.id.in_(job_ids)))
        all_jobs = jobs_result.scalars().all()

    jobs_map = {j.id: j for j in all_jobs}

    for match in matches:
        job = jobs_map.get(match.job_id)
        if not job:
            continue
        explain = await build_explainability(match=match, job=job, profile=profile)
        existing = json.loads(match.explainability_json or "{}")
        existing.update(explain)
        match.explainability_json = json.dumps(existing)

    await db.flush()
    return {**state, "explanations": [m.id for m in matches]}


async def ranking_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    matches = state.get("_matches", [])
    ranked = run_ranking_engine(matches=matches, top_n=50)
    await db.flush()
    return {**state, "ranked_jobs": [m.job_id for m in ranked], "_ranked_matches": ranked}


def should_run_career_coach(state: BackgroundState) -> str:
    """Always run Career Coach so roadmap stays fresh every cycle."""
    return "career_coach"


async def career_coach_node(state: BackgroundState) -> BackgroundState:
    db = state["db"]
    ranked = state.get("_ranked_matches", [])
    top_20 = ranked[:20]

    if not top_20:
        return {**state, "career_coach_output": {}}

    result = await db.execute(select(Profile).where(Profile.user_id == state["user_id"]))
    profile = result.scalar_one_or_none()

    # Fetch all jobs for ranked matches
    job_ids = [m.job_id for m in top_20]
    jobs_result = await db.execute(select(Job).where(Job.id.in_(job_ids)))
    jobs = jobs_result.scalars().all()
    jobs_map = {j.id: j for j in jobs}

    coach_output = await run_career_coach_agent(
        user_id=state["user_id"],
        top_matches=top_20,
        jobs_map=jobs_map,
        profile=profile,
        db=db,
    )
    return {**state, "career_coach_output": coach_output}


def build_background_graph():
    graph = StateGraph(BackgroundState)

    graph.add_node("job_discovery", job_discovery_node)
    graph.add_node("dedup", dedup_node)
    graph.add_node("matching", matching_node)
    graph.add_node("growth", growth_node)
    graph.add_node("explainability", explainability_node)
    graph.add_node("ranking", ranking_node)
    graph.add_node("career_coach", career_coach_node)

    graph.set_entry_point("job_discovery")
    graph.add_edge("job_discovery", "dedup")
    graph.add_edge("dedup", "matching")
    graph.add_edge("matching", "growth")
    graph.add_edge("growth", "explainability")
    graph.add_edge("explainability", "ranking")
    graph.add_conditional_edges(
        "ranking",
        should_run_career_coach,
        {"career_coach": "career_coach", "end": END},
    )
    graph.add_edge("career_coach", END)

    return graph.compile()


background_graph = build_background_graph()


async def run_background_graph(user_id: str, db) -> dict:
    initial_state = BackgroundState(
        user_id=user_id,
        jobs_fetched=[],
        jobs_deduped=[],
        matches=[],
        growth_scores=[],
        explanations=[],
        ranked_jobs=[],
        career_coach_output={},
        new_jobs_added=False,
        db=db,
        _raw_jobs=[],
        _new_jobs=[],
        _matches=[],
        _ranked_matches=[],
    )
    result = await background_graph.ainvoke(initial_state)
    return result
