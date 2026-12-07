# Nexora — Architecture, Design & Build Status

_Last reviewed: 2026-12-07, against commit `00c402d` plus the UI pass described at the end._

## 1. What Nexora is

A multi-tenant "Startup OS": one workspace where a company runs sales (CRM, marketing, support),
delivery (projects, meetings, documents), money (finance) and people (HR, team), with an AI copilot
across all of it. Every record belongs to an **organization**; users only ever see their own organization's data.

---

## 2. Architecture

### 2.1 Current architecture (what runs today)

```mermaid
flowchart LR
  subgraph Browser
    SPA["React 19 SPA (Vite)<br/>Router · Zustand · Axios"]
  end
  subgraph API["FastAPI app (uvicorn)"]
    MW["CORS · exception handlers · logging"]
    AUTH["JWT auth dependency<br/>get_current_user / get_current_organization"]
    MODS["12 domain modules<br/>router → service → repository"]
    AI["AI service<br/>Gemini REST call or canned reply"]
  end
  DB[("SQLite dev.db (local)<br/>or Postgres + pgvector")]
  REDIS[("Redis<br/>health check only")]
  GEM["Google Gemini API<br/>(optional)"]

  SPA -- "HTTPS JSON /api/v1 + Bearer JWT" --> MW --> AUTH --> MODS --> DB
  MODS --> AI --> GEM
  API -. ping .-> REDIS
```

- **Monolith, modular by domain.** One FastAPI process; each business area is a self-contained package.
- **Stateless auth.** JWT (HS256) holds `sub` (user id) and `org_id`; there is no refresh token.
- **Tenancy by column.** Each table has `organization_id`; repositories filter every query by it.
- **Infra provisioned but unused:** `docker-compose.yml` starts Postgres (pgvector image), Redis and MinIO, but
  only Postgres is actually used. Redis is pinged by `/health`; MinIO/S3 settings exist with no client code.

### 2.2 Target (final) architecture — what the code's skeleton is pointing at

```mermaid
flowchart LR
  SPA["React SPA<br/>React Query cache · RBAC-aware UI · charts"] --> GW["FastAPI API"]
  GW --> RBAC["RBAC: require_permission()"]
  RBAC --> MODS["Domain modules"]
  MODS --> PG[("Postgres + pgvector")]
  MODS --> S3[("MinIO / S3<br/>file uploads")]
  MODS --> R[("Redis<br/>cache · rate limit · queues")]
  R --> WK["Background workers<br/>emails · ingestion · reminders"]
  GW --> ORCH["AI orchestrator"]
  ORCH --> AG["Agents: CEO · Sales · Marketing · Finance<br/>HR · Project · Support"]
  AG --> TOOLS["Tools: read/write CRM, HR, finance,<br/>projects, marketing via services"]
  AG --> PROV["Providers: Gemini · Ollama"]
  AG --> RAG["RAG: ingestion → embeddings → pgvector retrieval"]
  RAG --> PG
  WK --> RAG
  GW -. WebSocket/SSE .-> SPA
```

The empty files under `backend/app/ai/` (`orchestrator.py`, `agents/*`, `tools/*`, `providers/*`, `rag/*`) and the
pgvector Postgres image show this was the intended direction: a multi-agent copilot that can read and act on
workspace data and answer from your own documents.

---

## 3. High-level design (HLD)

| Layer | Technology | Responsibility |
|---|---|---|
| Client | React 19, TypeScript, Vite 8, React Router 7, Zustand, Axios, lucide-react | Auth screens, app shell, one page per module, AI copilot panel, notifications bell |
| API | FastAPI, Pydantic v2 | REST under `/api/v1`, validation, OpenAPI docs at `/docs` |
| Auth | PyJWT, passlib (argon2/bcrypt) | Register (creates org on first user), login, `/auth/me` |
| Domain | 12 packages | CRM, HR, Projects, Finance, Documents, Meetings, Support, Marketing, Notifications, Analytics, Users, Organizations |
| Persistence | SQLAlchemy 2 async, Alembic | 35 tables, 2 migrations, naming convention for stable constraint names |
| AI | httpx → Gemini REST | Chat, summarize, generate copy (offline fallbacks) |
| Ops | Dockerfile (backend), docker-compose | Postgres, Redis, MinIO, backend container |

**Request lifecycle**

```mermaid
sequenceDiagram
  participant UI as React page
  participant AX as Axios client
  participant R as Router
  participant D as Dependencies
  participant S as Service
  participant Repo as Repository
  participant DB as Database
  UI->>AX: api.post('/crm/deals', body)
  AX->>R: POST /api/v1/crm/deals + Bearer JWT
  R->>D: get_current_user (decode JWT, load User)
  D-->>R: User (with organization_id)
  R->>S: CRMService(db, user).create_deal(DealCreate)
  S->>Repo: create(data, org_id)
  Repo->>DB: INSERT … organization_id = :org
  DB-->>Repo: row
  Repo-->>S: Deal model
  S-->>R: Deal
  R-->>AX: 201 DealResponse (Pydantic)
  AX-->>UI: data → setState → re-render
```

**Error contract.** `AppException` subclasses and validation errors return `{"error": {"code", "message", "details"}}`;
FastAPI `HTTPException` (used in auth) returns `{"detail": "..."}`. The frontend's `getErrorMessage()` handles both.

---

## 4. Low-level design (LLD)

### 4.1 Backend module layout (identical in every domain package)

```
app/<module>/
  models.py      SQLAlchemy models (Base + TimestampMixin), all with organization_id FK
  schemas.py     Pydantic Create / Update / Response models
  repository.py  Data access only; every query filtered by organization_id
  service.py     Business rules; built per request with (db session, current user)
  router.py      FastAPI routes; a _svc() dependency injects the service
```

`app/core/` holds cross-cutting code: `config.py` (env settings), `database.py` (engine, session, `Base`,
`TimestampMixin`), `security.py` (hashing, JWT), `dependencies.py` (current user / org), `exceptions.py`, `logging.py`,
`redis_client.py`. `app/api_router.py` mounts every module under its prefix.

### 4.2 Data model (35 tables)

| Module | Tables | Notes |
|---|---|---|
| Identity | `organizations`, `users`, `roles`, `permissions`, `user_role`, `role_permission` | RBAC tables exist, nothing enforces them yet; `is_superuser` is the only role check |
| CRM | `crm_companies`, `crm_contacts`, `crm_deals`, `crm_activities` | Deal stages: lead → qualified → proposal → negotiation → closed_won/lost |
| Projects | `projects`, `project_sprints`, `project_tasks`, `project_task_comments` | Kanban statuses drive the board |
| Finance | `finance_invoices`, `finance_invoice_line_items`, `finance_payments`, `finance_expenses`, `finance_budgets` | Money stored as Decimal (returned as strings in JSON) |
| HR | `hr_departments`, `hr_positions`, `hr_employees`, `hr_leave_requests` | Leave review endpoint approves/rejects |
| Documents | `document_folders`, `documents`, `document_versions` | Text content only; a version row is written on each edit |
| Meetings | `meetings`, `meeting_attendees`, `meeting_notes`, `meeting_action_items` | |
| Support | `support_tickets`, `support_ticket_comments` | |
| Marketing | `marketing_campaigns`, `marketing_leads` | |
| Notifications | `notifications` | Per user; polled by the UI every 30 s |

### 4.3 API surface (139 routes)

| Prefix | Endpoints |
|---|---|
| `/auth` | `POST /register`, `POST /login`, `GET /me` |
| `/users`, `/organizations` | `GET/PATCH /users/me`, `POST /users/me/password`, team CRUD (admin), `GET /organizations/me` |
| `/crm` | full CRUD for `/companies`, `/contacts`, `/deals`, `/activities` |
| `/projects` | CRUD for projects, `/sprints`, `/tasks`; task comments |
| `/finance` | CRUD for `/invoices`, `/expenses`, `/budgets`; create/list `/payments` |
| `/hr` | CRUD for `/departments`, `/positions`, `/employees`; `/leave-requests` + `/review` |
| `/documents` | CRUD for `/folders` and documents; `/{id}/versions` |
| `/meetings` | CRUD; notes, action items, attendees |
| `/support` | ticket CRUD; comments |
| `/marketing` | CRUD for `/campaigns`, `/leads` |
| `/notifications` | list, unread count, mark read / read-all, delete |
| `/analytics` | `/overview`, `/crm`, `/projects`, `/finance` (aggregates) |
| `/ai` | `GET /status`, `/chat`, `/summarize`, `/generate-copy` |

### 4.4 Frontend structure

```
src/
  main.tsx, App.tsx          Router; ProtectedRoute wraps pages in AppLayout; global <Toaster/>
  services/api.ts            Axios instance, JWT header, 401 handling, getErrorMessage()
  stores/authStore.ts        Zustand: token (localStorage), user, login/register/logout/fetchMe
  layouts/AppLayout.tsx      Sidebar (grouped nav), top bar (breadcrumb, org, bell), mobile drawer, AI copilot
  components/                AiAssistant, NotificationBell, Toast
  features/<module>/         One page per module (CRM, Projects, Finance, HR, Documents, Meetings,
                             Support, Marketing, Team, Dashboard, auth)
  index.css                  The whole design system (tokens, layout, forms, tables, badges, modal…)
```

Pages fetch with `useEffect` + `useState`. `@tanstack/react-query` is installed but not used.

---

## 5. Build status: an honest estimate

**Overall: about 45% of the target product.**

| Area | Done | What exists | What's missing |
|---|---|---|---|
| Backend core (config, DB, auth, errors, logging) | **85%** | JWT login/register, tenancy, error handlers, migrations | refresh tokens, password reset, email verification, invites, rate limiting |
| Backend domain APIs (12 modules) | **80%** | 139 routes, full CRUD almost everywhere | pagination/filtering/sorting (`common/pagination.py` is empty), RBAC enforcement, audit log, soft delete |
| Backend platform services | **15%** | Redis ping, S3 settings | file uploads (MinIO), caching, background jobs, email, WebSocket/SSE realtime |
| AI layer | **35%** | Gemini + Ollama providers (`app/ai/providers/`), auto provider selection, `/ai/status`, chat grounded in a live per-org workspace snapshot (KPIs, top deals, open tasks, open tickets), copilot UI with setup guidance | tool calling (actions), orchestrator + agents, RAG over documents, streaming replies |
| Frontend | **55%** | auth, shell, dashboard, 9 module pages, profile page (edit name, change password), copilot panel, notifications | edit/delete in most pages (4 of 45 update/delete APIs used), detail views, analytics charts, org settings, RBAC-aware UI, React Query, tests |
| Testing | **35%** | 40 backend API tests passing | no tests for HR, Projects or Finance; no frontend tests; no E2E |
| DevOps & docs | **25%** | backend Dockerfile, compose, README (new) | frontend container, CI pipeline, production config, secrets management, monitoring |

---

## 6. What's left to build, in a sensible order

1. **Make the existing product complete (frontend).** Edit/delete and detail views for every module (the APIs exist),
   finance budgets/payments screens, HR departments/positions, task comments, meeting attendees. Move data fetching to
   React Query for caching and refetch.
2. **Security & multi-user correctness.** Enforce RBAC with a `require_permission()` dependency and seed default roles;
   proper invite flow instead of "join org by typing its name" (today anyone who registers with an existing org name joins
   it); refresh tokens; password reset; rate-limit auth.
3. **Pagination and search** on every list endpoint, then server-side filtering in the UI.
4. **File storage.** Upload/download through MinIO/S3 for documents, invoices and attachments.
5. **AI, step by step.** Provider abstraction (Gemini/Ollama) → tools that call existing services → one agent end to end
   (e.g. Sales) → orchestrator routing → RAG over documents with pgvector. Update the model id: `gemini-1.5-flash` is outdated.
6. **Analytics UI.** Charts for `/analytics/crm|projects|finance`, which the frontend doesn't call yet.
7. **Realtime & background work.** Redis-backed jobs (emails, reminders, ingestion); SSE/WebSocket for notifications instead of 30 s polling.
8. **Quality & ops.** Tests for HR/Projects/Finance, frontend tests, CI (pytest, build, lint), frontend Dockerfile,
   production settings (strong `JWT_SECRET_KEY`, no SQLite), stop committing `dev.db`.

## 7. Known issues found during review

- `requirements.txt` lacked `greenlet`, so the async engine and every test failed to import. **Fixed** (`sqlalchemy[asyncio]`).
- A wrong password on the login page triggered the 401 interceptor, which reloaded the page and hid the error. **Fixed.**
- Error messages never reached users: pages read `response.data.message`, the API sends `error.message` or `detail`. **Fixed** with `getErrorMessage()`.
- Ten CSS classes used by every page (`form-input`, `form-select`, `form-textarea`, `btn-secondary`, `table`,
  `table-container`, `badge-success/info/warning/danger/neutral`) were never defined, so all forms were raw browser controls. **Fixed.**
- `npm run build` failed on an unused import in `DocumentsPage.tsx`. **Fixed.**
- `backend/.env.example` had been deleted; **re-added.**
- Open: registering with an existing organization name silently joins that organization (tenant-isolation risk).
- Open: the default `JWT_SECRET_KEY` is weak and PyJWT warns about it on every request.
- Open: `backend/dev.db` is committed to git, so local test data ends up in commits.
