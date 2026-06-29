"""
Application Generation Graph — triggered when user clicks "Generate Application Package".
Flow: Resume Agent → Cover Letter Agent → Interview Prep Agent → Notification Agent
"""

import json
import uuid
from typing import TypedDict
from langgraph.graph import StateGraph, END
from sqlalchemy import select, delete
from backend.db.models import Job, Profile, Match, GeneratedDoc, Application
from backend.agents.resume_agent import run_resume_agent
from backend.agents.cover_letter_agent import run_cover_letter_agent
from backend.agents.interview_prep_agent import run_interview_prep_agent
from datetime import datetime


class ApplicationState(TypedDict):
    user_id: str
    user_email: str
    job_id: str
    profile: object
    job: object
    match: object
    resume_draft: str
    validation_flags: list[str]
    resume_final: str
    cover_letter: str
    interview_prep: dict
    db: object


async def resume_node(state: ApplicationState) -> ApplicationState:
    resume, flags = await run_resume_agent(
        user_id=state["user_id"],
        job=state["job"],
        profile=state["profile"],
        db=state["db"],
    )
    return {**state, "resume_final": resume, "validation_flags": flags}


async def cover_letter_node(state: ApplicationState) -> ApplicationState:
    cover_letter = await run_cover_letter_agent(
        user_id=state["user_id"],
        job=state["job"],
        profile=state["profile"],
        match=state["match"],
        db=state["db"],
    )
    return {**state, "cover_letter": cover_letter}


async def interview_prep_node(state: ApplicationState) -> ApplicationState:
    prep = await run_interview_prep_agent(
        user_id=state["user_id"],
        job=state["job"],
        profile=state["profile"],
        match=state["match"],
        db=state["db"],
    )
    return {**state, "interview_prep": prep}


async def persist_docs_node(state: ApplicationState) -> ApplicationState:
    db = state["db"]
    now = datetime.utcnow()

    # Delete existing docs for this user+job to prevent triplication
    from sqlalchemy import delete
    await db.execute(
        delete(GeneratedDoc).where(
            GeneratedDoc.user_id == state["user_id"],
            GeneratedDoc.job_id == state["job_id"],
        )
    )

    for doc_type, content in [
        ("resume", state["resume_final"]),
        ("cover_letter", state["cover_letter"]),
        ("interview_prep", json.dumps(state["interview_prep"])),
    ]:
        doc = GeneratedDoc(
            id=str(uuid.uuid4()),
            user_id=state["user_id"],
            job_id=state["job_id"],
            type=doc_type,
            content=content,
            validation_flags_json=(
                json.dumps(state["validation_flags"]) if doc_type == "resume" else None
            ),
            created_at=now,
        )
        db.add(doc)

    await db.flush()
    return state


async def notification_node(state: ApplicationState) -> ApplicationState:
    """Stub — Gmail MCP removed. Package is stored in DB and available for download."""
    return {**state, "notification_sent": False}


def build_application_graph():
    graph = StateGraph(ApplicationState)

    graph.add_node("resume", resume_node)
    graph.add_node("cover_letter_gen", cover_letter_node)
    graph.add_node("interview_prep_gen", interview_prep_node)
    graph.add_node("persist_docs", persist_docs_node)
    graph.add_node("notification", notification_node)

    graph.set_entry_point("resume")
    graph.add_edge("resume", "cover_letter_gen")
    graph.add_edge("cover_letter_gen", "interview_prep_gen")
    graph.add_edge("interview_prep_gen", "persist_docs")
    graph.add_edge("persist_docs", "notification")
    graph.add_edge("notification", END)

    return graph.compile()


application_graph = build_application_graph()


async def run_application_graph(
    user_id: str,
    user_email: str,
    job_id: str,
    db,
) -> ApplicationState:
    # Load all required objects from DB
    from sqlalchemy import select

    job_result = await db.execute(select(Job).where(Job.id == job_id))
    job = job_result.scalar_one_or_none()

    profile_result = await db.execute(select(Profile).where(Profile.user_id == user_id))
    profile = profile_result.scalar_one_or_none()

    match_result = await db.execute(
        select(Match).where(Match.user_id == user_id, Match.job_id == job_id)
    )
    match = match_result.scalar_one_or_none()

    if not job or not profile or not match:
        raise ValueError("Missing required data: job, profile, or match not found")

    initial_state = ApplicationState(
        user_id=user_id,
        user_email=user_email,
        job_id=job_id,
        profile=profile,
        job=job,
        match=match,
        resume_draft="",
        validation_flags=[],
        resume_final="",
        cover_letter="",
        interview_prep={},
        db=db,
    )

    result = await application_graph.ainvoke(initial_state)
    return result
