# CareerCopilot AI — Agentic Career Intelligence Platform

> **Which jobs should I spend my time applying to? Why? What am I missing? How do I improve my chances?**

CareerCopilot is a multi-agent AI platform that helps job seekers make smarter application decisions. It discovers real-time job listings, semantically matches them against your profile, explains *why* each job fits, identifies skill gaps, generates tailored ATS-optimised resumes and cover letters, prepares you for interviews, and builds a personalised learning roadmap from aggregated job market data.

---

## Architecture Overview

```
                          USER
                            |
                      Streamlit UI (port 8501)
                            |
                       FastAPI API (port 8000)
                            |
             ┌──────────────┴──────────────┐
             │                             │
    Profile Processing           Background Intelligence
         (on upload)               (APScheduler, 4h)
             │                             │
      Profile Agent              Job Discovery Agent
             │                      Dedup Agent
      ChromaDB + SQLite           Matching Agent
                                  Growth Agent
                                  Explainability Engine
                                  Ranking Engine
                                  Career Coach Agent
                                             │
                              Application Generation
                                   (on demand)
                                             │
                                   Resume Agent (+ Validation)
                                   Cover Letter Agent
                                   Interview Prep Agent
```

### 3 Distinct Flows

**Flow 1 — Profile Processing** (triggered on resume upload)
- PDF → `pdfplumber` → raw text → Claude → structured profile JSON
- Embeds profile into ChromaDB for semantic similarity search

**Flow 2 — Background Intelligence** (APScheduler, every 4 hours)
- Fetches real jobs from Adzuna API across Bangalore, Mumbai, Gurgaon, Hyderabad
- Deduplicates by hash, embeds with `paraphrase-MiniLM-L3-v2`
- Scores each job: `Match Score = 45% skills + 25% projects + 15% domain + 10% experience + 5% location`
- Growth Potential Agent (Claude) analyses skill gaps and market demand
- `Final Score = 0.6 × Match + 0.4 × Growth`
- Career Coach Agent aggregates gaps across top 20 jobs → learning roadmap

**Flow 3 — Application Generation** (triggered on demand)
- Resume Agent: generates ATS-optimised resume using only facts from your profile
- Validation loop: Claude audits its own output for hallucinations, revises if flagged
- Cover Letter Agent: 200-word personalised letter
- Interview Prep Agent: 5 technical + 5 behavioural + 3 project questions

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit |
| Backend | FastAPI + Uvicorn |
| Database | SQLite (dev) / PostgreSQL (prod) |
| Vector DB | ChromaDB |
| LLM | Anthropic Claude (claude-sonnet-4-5, claude-haiku-4-5) |
| Embeddings | sentence-transformers paraphrase-MiniLM-L3-v2 |
| Agent Framework | LangGraph |
| Job Source | Adzuna API |
| Scheduling | APScheduler (inside FastAPI process) |
| Auth | JWT (python-jose + bcrypt) |
| PDF Parsing | pdfplumber |
| PDF Generation | reportlab |
| Deployment | Docker Compose |

---

## Agent Inventory

| Agent | Type | What it does |
|---|---|---|
| `profile_agent` | LLM | Extracts structured profile from PDF resume |
| `job_discovery_agent` | API | Fetches jobs from Adzuna across 4 Indian cities |
| `dedup_agent` | Deterministic | Hash-based deduplication, ChromaDB embedding |
| `matching_agent` | Hybrid | Cosine similarity + weighted keyword scoring |
| `growth_agent` | LLM (batched) | Analyses skill gaps, estimates learning effort |
| `explainability_engine` | Pure function + LLM | Builds per-job explanation + NL recommendation |
| `ranking_engine` | Pure function | Computes final score, sorts top N |
| `career_coach_agent` | LLM | Aggregates gaps across top 20 jobs → roadmap |
| `resume_agent` | LLM + Validation | ATS resume with hallucination-prevention loop |
| `cover_letter_agent` | LLM | 200-word personalised cover letter |
| `interview_prep_agent` | LLM | Technical + behavioural + project questions |

---

## Key Design Decisions

- **Salary excluded from match score** — Adzuna salary data is missing on ~40% of listings; including it would silently skew results
- **Validation as Tool, not Agent** — Resume validation is a deterministic diff (generated vs source), not a reasoning loop
- **Explainability Engine is a pure function** — Data already exists from Matching Agent; LLM only generates the single NL recommendation sentence
- **Growth Agent batches 10 jobs per Claude call** — reduces API calls from N to N/10
- **Career Coach only runs on valid JSON output** — the API selects the most recent log entry with non-empty skill_gaps

---

## Project Structure

```
careercopilot/
├── backend/
│   ├── main.py                    # FastAPI app, router registration, lifespan
│   ├── scheduler.py               # APScheduler — runs background graph every 4h
│   ├── config.py                  # Pydantic Settings, env vars
│   ├── api/routes/
│   │   ├── auth.py                # JWT register/login
│   │   ├── profile.py             # Resume upload, profile retrieval
│   │   ├── jobs.py                # Ranked jobs (excludes ignored)
│   │   ├── applications.py        # Save/apply/ignore, generate package, PDF download
│   │   ├── career_coach.py        # Learning roadmap endpoint
│   │   └── agent_logs.py          # Observability endpoint
│   ├── agents/                    # All 11 agents (see table above)
│   ├── orchestrator/
│   │   ├── background_graph.py    # LangGraph 7-node background intelligence
│   │   └── application_graph.py   # LangGraph 5-node application generation
│   ├── db/
│   │   ├── models.py              # SQLAlchemy models (7 tables)
│   │   ├── session.py             # Async session factory
│   │   └── chroma.py              # ChromaDB client + collection setup
│   ├── schemas/                   # Pydantic request/response schemas
│   └── utils/
│       ├── embeddings.py          # sentence-transformers wrapper
│       ├── scoring.py             # Match formula, risk label logic
│       ├── pdf_parser.py          # pdfplumber text extraction
│       ├── pdf_generator.py       # reportlab PDF generation
│       └── logger.py              # Agent observability log writer
├── frontend/
│   └── app.py                     # Streamlit UI (all pages)
├── mcp/
│   └── gmail_server.py            # Custom Gmail MCP server (FastAPI)
├── start.py                       # Single-command launcher
├── docker-compose.yml
├── Dockerfile.backend
├── Dockerfile.frontend
├── requirements.txt
└── .env.example
```

---

## Setup & Running

### Prerequisites
- Python 3.11+
- [Adzuna API credentials](https://developer.adzuna.com) (free tier)
- Anthropic API key

### Local Setup

```bash
git clone https://github.com/harshitamatkan2511/careercopilot.git
cd careercopilot

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Start everything
python start.py
```

Opens `http://localhost:8501` in your browser automatically.

### Environment Variables

```env
ANTHROPIC_API_KEY=your_key_here
ANTHROPIC_BASE_URL=https://api.anthropic.com    # or your proxy
ADZUNA_APP_ID=your_app_id
ADZUNA_API_KEY=your_api_key
JWT_SECRET_KEY=generate_with_secrets_module
DATABASE_URL=sqlite+aiosqlite:///./careercopilot.db
CHROMADB_PATH=./chroma_store
SCHEDULER_INTERVAL_HOURS=4
```

### Docker Compose

```bash
cp .env.example .env  # fill in your keys
docker-compose up -d
```

---

## Database Schema

```
users           — accounts (id, email, hashed_password)
profiles        — extracted resume data (raw_text, parsed_json)
jobs            — deduplicated Adzuna listings
matches         — per-user job scores (match, growth, final, explainability)
applications    — user actions (saved | applied | ignored)
generated_docs  — resume / cover letter / interview_prep content
agent_logs      — full observability (agent, duration, tokens, status)
```

---

## What This Demonstrates

| Skill | Where |
|---|---|
| Multi-Agent Architecture | 11 agents across 3 LangGraph flows |
| LangGraph | Two state machines with conditional edges |
| RAG | ChromaDB + semantic job matching |
| Prompt Engineering | Hallucination-prevention, structured extraction, batch analysis |
| Explainable AI | Per-job score breakdown + NL explanations |
| Observability | `agent_logs` table — full input/output/duration/token tracking |
| FastAPI | Full REST API with JWT auth |
| Background Scheduling | APScheduler, 4h cadence, multi-user |
| Production Design | Docker Compose, env config, SQLite→PostgreSQL swap path |

---

## Resume Description

> Built an Agentic Career Intelligence Platform using FastAPI, LangGraph, ChromaDB, Anthropic Claude, and sentence-transformers. Designed multi-agent workflows for real-time job discovery via Adzuna API, semantic job matching with explainable scoring, growth-potential analysis, hallucination-safe resume tailoring with validation loop, cover letter generation, and interview preparation. Implemented vector search with local embeddings, full agent observability, background scheduling with APScheduler, and a Career Coach Agent that generates personalised learning roadmaps from aggregated job market data. Production-style architecture with Docker Compose deployment.
