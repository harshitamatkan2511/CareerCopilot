from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.db.session import init_db
from backend.db.chroma import get_chroma_client
from backend.scheduler import start_scheduler, shutdown_scheduler
from backend.api.routes import auth, profile, jobs, applications, career_coach
from backend.api.routes.agent_logs import router as agent_logs_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    get_chroma_client()  # initialise ChromaDB collections
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(
    title="CareerCopilot API",
    description="Agentic Career Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://frontend:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(jobs.router)
app.include_router(applications.router)
app.include_router(career_coach.router)
app.include_router(agent_logs_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
