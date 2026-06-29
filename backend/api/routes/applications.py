import uuid
import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from io import BytesIO

from backend.db.session import get_db
from backend.db.models import User, Application, GeneratedDoc
from backend.schemas.application import ApplicationOut, GeneratedDocOut, ApplicationStatusUpdate
from backend.orchestrator.application_graph import run_application_graph
from backend.api.routes.auth import get_current_user

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("/docs/available")
async def get_jobs_with_docs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns list of job_ids that have generated docs — single call replaces N per-job calls."""
    result = await db.execute(
        select(GeneratedDoc.job_id)
        .where(GeneratedDoc.user_id == current_user.id)
        .distinct()
    )
    return [row[0] for row in result.fetchall()]


@router.post("/{job_id}/save", response_model=ApplicationOut)
async def save_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _upsert_application(job_id, current_user.id, "saved", db)


@router.post("/{job_id}/ignore", response_model=ApplicationOut)
async def ignore_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _upsert_application(job_id, current_user.id, "ignored", db)


@router.post("/{job_id}/apply", response_model=ApplicationOut)
async def apply_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _upsert_application(job_id, current_user.id, "applied", db)


@router.post("/{job_id}/generate")
async def generate_application_package(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        result = await run_application_graph(
            user_id=current_user.id,
            user_email=current_user.email,
            job_id=job_id,
            db=db,
        )
        return {
            "status": "success",
            "notification_sent": result.get("notification_sent", False),
            "validation_flags": result.get("validation_flags", []),
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{job_id}/docs/{doc_type}/pdf")
async def download_doc_pdf(
    job_id: str,
    doc_type: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(GeneratedDoc).where(
            GeneratedDoc.user_id == current_user.id,
            GeneratedDoc.job_id == job_id,
            GeneratedDoc.type == doc_type,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    from backend.utils.pdf_generator import text_to_pdf
    pdf_bytes = text_to_pdf(doc.content, title=doc_type.replace("_", " ").title())

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={doc_type}_{job_id[:8]}.pdf"},
    )


@router.get("/{job_id}/docs", response_model=list[GeneratedDocOut])
async def get_generated_docs(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(GeneratedDoc).where(
            GeneratedDoc.user_id == current_user.id,
            GeneratedDoc.job_id == job_id,
        )
    )
    docs = result.scalars().all()
    if not docs:
        raise HTTPException(status_code=404, detail="No documents generated for this job yet")
    return docs


async def _upsert_application(
    job_id: str, user_id: str, status: str, db: AsyncSession
) -> Application:
    result = await db.execute(
        select(Application).where(
            Application.user_id == user_id,
            Application.job_id == job_id,
        )
    )
    app = result.scalar_one_or_none()

    if app:
        app.status = status
        if status == "applied":
            app.applied_at = datetime.utcnow()
    else:
        app = Application(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_id=job_id,
            status=status,
            applied_at=datetime.utcnow() if status == "applied" else None,
        )
        db.add(app)

    await db.flush()
    return app
