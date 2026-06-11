# Chat2Study v0.2.0

Production-hardening release: the API is now safe to expose to multiple users, ingestion no longer blocks requests, and Google Gemini is the default provider with all other providers still one env var away.

## Highlights

### Security & multi-user
- All chat data routes now require a JWT (`Authorization: Bearer`) — previously every endpoint was unauthenticated
- Chats, sources, artifacts, jobs, notes, search, and Q&A are scoped to the authenticated user; cross-user access returns 404
- `APP_ENV=production` enables strict startup checks: the API refuses to boot with the default `SECRET_KEY` or default MinIO credentials, and `/docs` is disabled
- Unhandled errors are logged with tracebacks and returned as generic 500s — internal details no longer leak into responses

### Async ingestion
- `POST /chats/{id}/ingest` returns **202 + job** in milliseconds instead of blocking 30–90 s; the pipeline runs as a background task with its own DB session
- The web ingest form polls `GET /jobs/{id}` with progress feedback until the job completes or fails

### Gemini-first multi-provider support
- Default chat + embedding provider is now **Google Gemini** (`gemini-2.5-flash` / `models/gemini-embedding-001`)
- OpenAI, Anthropic, and Ollama remain fully supported, with built-in default model names (`gpt-4o-mini`, `claude-sonnet-4-6`, `llama3.2:3b`) — switching is a single env var
- Missing API keys fail fast with an error naming the exact variable to set
- `GET /providers` reports which providers are actually configured

### Retrieval correctness
- Queries are embedded with the same provider each chat's chunks were indexed with, so switching `DEFAULT_EMBEDDING_PROVIDER` no longer silently breaks existing chats; re-index via `POST /chats/{id}/index` to migrate

### Operations
- New `GET /health/ready` readiness probe verifying PostgreSQL and object storage (503 when degraded)
- Structured logging with `LOG_LEVEL`; CORS origins configurable via `CORS_ORIGINS`
- API Dockerfile installs Chromium for Playwright and applies Alembic migrations on start — containerized capture works out of the box
- CI now enforces `ruff format --check` in addition to lint, import check, and the web production build

## Breaking changes
- All endpoints except `/health`, `/health/ready`, `/auth/register`, and `/auth/login` now require authentication
- `POST /chats/{id}/ingest` returns a `Job` (202) instead of the full workflow result — poll `GET /jobs/{id}`
- Artifact download returns `{ "url": <presigned S3 URL> }` JSON instead of a 307 redirect
- The API environment flag is `APP_ENV` (was `NODE_ENV`)
- Chats ingested before v0.2.0 have no owner and are not visible to any account; attach them with `UPDATE chats SET user_id = <id> WHERE user_id IS NULL`

## Upgrade notes
1. `cp .env.example .env` diff — new vars: `APP_ENV`, `LOG_LEVEL`, `CORS_ORIGINS`, `SECRET_KEY`
2. Set `GOOGLE_API_KEY` (or change `DEFAULT_CHAT_PROVIDER` / `DEFAULT_EMBEDDING_PROVIDER`)
3. For production: `APP_ENV=production`, a strong `SECRET_KEY`, and real S3 credentials are mandatory
