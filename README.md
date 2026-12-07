# Nexora — Startup OS

An all-in-one, multi-tenant workspace for startups: CRM, projects, finance, HR, documents,
meetings, support, marketing, notifications, analytics and an AI copilot.

- **Backend:** FastAPI · SQLAlchemy 2 (async) · Alembic · Pydantic v2 · JWT — `backend/`
- **Frontend:** React 19 · TypeScript · Vite · React Router 7 · Zustand · Axios — `frontend/`

Architecture, high/low-level design and build status: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

Prerequisites: Python 3.12+ and Node 20+. Docker is optional.

### 1. Backend (http://localhost:8000, API docs at http://localhost:8000/docs)

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # defaults to the bundled SQLite dev.db
.venv/bin/uvicorn app.main:app --reload --port 8000
```

With SQLite and no Redis, `/api/v1/health` reports `"degraded"` — that is expected and the app works.

**Full stack with Postgres, Redis and MinIO** instead:

```bash
cd backend
docker compose up -d postgres redis minio
# in .env, switch DATABASE_URL to the postgresql+asyncpg line
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Or run everything, backend included, with `docker compose up --build`.

### 2. Frontend (http://localhost:5173)

```bash
cd frontend
npm install
npm run dev
```

The frontend calls `http://localhost:8000/api/v1` by default; override with `VITE_API_URL` in `frontend/.env`.

Open http://localhost:5173 and click **Create a workspace**. The first user of a new organization becomes its admin.
Use a real-looking email domain (e.g. `example.com`); reserved TLDs like `.test` are rejected by the validator.

### Turning on the AI copilot

The copilot needs a model. Pick one:

- **Local and free (Ollama):** install from https://ollama.com, then run `ollama pull llama3.2`. The backend picks it up automatically.
- **Gemini:** put `GEMINI_API_KEY=...` in `backend/.env` (free key at https://aistudio.google.com/apikey) and restart the backend.

`GET /api/v1/ai/status` (and the dot in the copilot header) shows which model is active.

### Tests and checks

```bash
cd backend && .venv/bin/python -m pytest -q      # SQLite in-memory; never calls a real LLM
cd frontend && npm run build && npm run lint      # type-check + bundle, oxlint
```
