"""FastAPI application: CORS, startup, routers."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.config import CORS_ORIGINS
from backend.database import init_db, run_seed_if_empty
from backend.routers import agent, tickets, tools, flows
from backend.config import DB_URL, MEMORY_POSTGRES_DSN, AUTH0_DOMAIN, UMAMI_ORIGIN
import logging

logger = logging.getLogger(__name__)

# The access log must not record query strings (emails, typed places, coordinates, tokens). Installed at import and again at startup, in case the server reconfigured logging in between; it is idempotent.
from backend.shared.log_privacy import install_log_privacy  # noqa: E402
from backend.shared.monitoring import init_monitoring  # noqa: E402

install_log_privacy()
# Before the app is built, so the FastAPI integration wraps it.
init_monitoring("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB schema, then seed from JSON only when tables are empty (in thread, so event loop is not blocked)."""
    install_log_privacy()
    loop = asyncio.get_event_loop()

    await loop.run_in_executor(None, init_db)
    await loop.run_in_executor(None, run_seed_if_empty)

    # Guidelines layer (GL-4): seed FD/MAS the first time the synthesis table is
    # empty. Best-effort — the tables come from the alembic migration, so a
    # not-yet-migrated dev DB just skips it rather than failing startup.
    try:
        from backend.guidelines.seed import seed_guidelines_if_empty

        await loop.run_in_executor(None, seed_guidelines_if_empty)
    except Exception as exc:  # noqa: BLE001 — never block boot on seed
        logger.warning("Guidelines seed skipped: %s", exc)

    # Memory: best-effort schema init (do not fail startup)
    if MEMORY_POSTGRES_DSN:
        try:
            from backend.memory.postgres import PostgresMemoryStore

            await PostgresMemoryStore().ensure_schema()
        except Exception as exc:
            logger.warning("Memory store init failed, running without persistent memory: %s", exc)

    # Research queue (RES-2): recover jobs a previous process left mid-flight.
    # A worker that died leaves its row `running`; requeue_stale returns it to
    # `queued` (or fails it past max attempts) so the durable queue resumes.
    # Best-effort — never block startup if the DB is unreachable.
    if DB_URL:
        try:
            from backend.research_queue import get_scheduler
            from backend.services.disease_bootstrap import register_research_factories

            scheduler = get_scheduler()
            # Register factories BEFORE starting so a stale job requeued at boot can be
            # rebuilt from its payload when a worker claims it (rather than failed).
            register_research_factories(scheduler)
            # start() reaps stale jobs AND starts the worker pool, so a deploy/crash
            # resumes (or drains) the durable queue immediately. In prod the web sets
            # RESEARCH_QUEUE_MAX_CONCURRENT=0, so this reaps stale jobs but starts ZERO
            # worker coroutines — the dedicated `backend.worker` process runs research.
            await scheduler.start()
        except Exception as exc:
            logger.warning("Research queue stale-recovery skipped: %s", exc)
    yield
    # shutdown – nothing to close (SQLite, no connection pool)


app = FastAPI(
    title="GeneGuidelines API",
    description="Backend API for the GeneGuidelines living-guidelines workflow engine.",
    version="0.1.0",
    lifespan=lifespan,
)

# The public directory response is megabytes of JSON (one row per clinician) and it
# grows with every research run. Uncompressed it is the heaviest thing a parent on a
# phone downloads, so compress anything non-trivial before it leaves the app.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Type", "X-Request-ID"],
)


# Auth0 token exchange (POST /oauth/token) + userinfo run from the SPA's JS, so the
# bundled-app CSP must allow XHR to the Auth0 tenant — otherwise `connect-src 'self'`
# blocks the code→token exchange and login silently fails (no token, isAuthenticated
# stays false). Derived from AUTH0_DOMAIN so it tracks the tenant and adds nothing when
# Auth0 is unconfigured (dev / self-hosted).
_AUTH0_CONNECT_SRC = f" https://{AUTH0_DOMAIN}" if AUTH0_DOMAIN else ""


def _content_security_policy_for_path(path: str) -> str:
    """Strict default for JSON API; relaxed for Swagger/ReDoc + bundled SPA."""
    if path.startswith("/docs") or path.startswith("/redoc") or path == "/openapi.json":
        return (
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
            "font-src 'self' https://cdn.jsdelivr.net; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )
    # API responses keep the strict policy; the bundled SPA at / needs a relaxed one for Vite-built assets, same-origin XHR, the Auth0 tenant and the self-hosted Umami tracker. Fonts are self-hosted since 2026-11-20 — Google Fonts sent every visitor's IP to Google.
    if not path.startswith("/api") and path != "/health":
        return (
            "default-src 'self'; "
            f"script-src 'self' {UMAMI_ORIGIN}; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob: https://*.tile.openstreetmap.org; "
            "font-src 'self' data:; "
            f"connect-src 'self'{_AUTH0_CONNECT_SRC} {UMAMI_ORIGIN}; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )
    return "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


# Public read endpoints whose responses can be safely cached for 60s by browsers
# and 300s by a CDN. None of these depend on per-user state or carry secrets.
_PUBLIC_READ_PATH_PREFIXES: tuple[str, ...] = (
    "/api/diseases",
    "/api/doctors",
    "/api/catalog/",
    "/api/guideline-prs",
)


@app.middleware("http")
async def security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-XSS-Protection"] = "0"
    response.headers["Permissions-Policy"] = "geolocation=(self), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = _content_security_policy_for_path(request.url.path)
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.method == "GET" and any(
        request.url.path.startswith(prefix) for prefix in _PUBLIC_READ_PATH_PREFIXES
    ):
        response.headers["Cache-Control"] = "public, max-age=60, s-maxage=300"
        response.headers["Vary"] = "Accept-Encoding"
    return response

# Mount agent router under /api/agent/... (explicit prefix avoids 404 on approval-pending).
app.include_router(agent.router, prefix="/api/agent", tags=["agent"])
app.include_router(tickets.router, prefix="/api")
app.include_router(tools.router, prefix="/api")
app.include_router(flows.router, prefix="/api")

from backend.account.api import router as account_router  # noqa: E402
from backend.content.api import router as content_disease_router  # noqa: E402
from backend.disease_index.api import router as disease_index_router  # noqa: E402
from backend.doctor_contributions.api import router as doctor_contributions_router  # noqa: E402
from backend.guidelines.api import router as guidelines_router  # noqa: E402
from backend.guidelines.bibliography.api import router as bibliography_router  # noqa: E402
from backend.subscriptions.api import router as subscriptions_router  # noqa: E402
from backend.routers import content, doctor_finder, doctor_requests, feedback, geo, pipeline  # noqa: E402

# The new content module owns GET /api/diseases and GET /api/diseases/{slug};
# the legacy `content` router below still serves the other content endpoints
# until they are migrated in Phase 2. Registration order matters — the new
# router must come first so its routes win the match.
app.include_router(content_disease_router, prefix="/api")
# Account domain (Auth0 JWT) — /api/account/me, /api/account/users.
app.include_router(account_router, prefix="/api")
# Parent contributions (DOC-5) — POST/PATCH on /api/doctors/... Registered
# BEFORE the legacy `content` router so its literal paths
# (/doctors/submissions, /doctors/contributions/pending) win over that
# router's GET /doctors/{slug} catch-all.
app.include_router(doctor_contributions_router, prefix="/api")
# Clinician GDPR requests (correction / removal) — POST /api/doctors/{slug}/requests; before the legacy `content` router like the other doctor sub-paths.
app.include_router(doctor_requests.router, prefix="/api")
# Guidelines layer (GL-4) — GET /api/diseases/{slug}/{source-documents,
# guideline-synthesis,guideline-suggestions,synthesis-signals}. Before the
# legacy `content` router so its literal sub-paths win the match.
app.include_router(guidelines_router, prefix="/api")
# Analyzed bibliography (researcher-facing audit of the engine's run) —
# GET /api/diseases/{slug}/bibliography. Before the legacy `content` router so
# its literal sub-path wins the match.
app.include_router(bibliography_router, prefix="/api")
app.include_router(subscriptions_router, prefix="/api")
app.include_router(content.router, prefix="/api")
app.include_router(disease_index_router, prefix="/api/disease-index", tags=["disease_index"])
app.include_router(doctor_finder.router, prefix="/api/doctor-finder", tags=["doctor_finder"])
app.include_router(pipeline.router, prefix="/api/pipeline", tags=["pipeline"])
from backend.guidelines.points.api import router as guideline_points_admin_router  # noqa: E402

app.include_router(guideline_points_admin_router, prefix="/api/pipeline", tags=["pipeline"])
app.include_router(geo.router, prefix="/api")
app.include_router(feedback.router, prefix="/api")


@app.get("/api-info")
def api_info():
    """API root – links to docs and API sections."""
    return {
        "app": "GeneGuidelines API",
        "docs": "/docs",
        "health": "/health",
        "api": {
            "diseases": "/api/diseases",
            "disease_index_suggest": "/api/disease-index/suggest",
            "disease_index_wider_search": "/api/disease-index/wider-search",
            "catalog_stats": "/api/catalog/stats",
            "tickets": "/api/tickets",
            "tools": "/api/tools/catalog",
            "flows": "/api/flows",
            "agent_run": "/api/agent/run/{ticket_id}",
            "agent_trace": "/api/agent/trace/{execution_id}",
        },
    }


@app.get("/health")
def health():
    """Health check."""
    logger.debug("health called")
    return {"status": "ok"}


# Serve the bundled public SPA (frontend-public/dist → /app/static, copied in
# Dockerfile.backend). The public app is a HISTORY-mode SPA, so an unknown
# non-API, non-asset path must resolve to index.html — otherwise a deep link
# such as /diseases/fd 404s on a hard refresh or a crawler visit.
# StaticFiles(html=True) only does that for *directory* requests, so an explicit
# catch-all is required. Registered LAST (after every /api router, /api-info and
# /health) so those win the match; only genuinely unknown paths reach here.
from pathlib import Path as _Path  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles as _StaticFiles  # noqa: E402

_static_dir = _Path("/app/static")
_static_root = _static_dir.resolve()

# Framework/API paths that must never be answered with the SPA shell — an
# unknown one returns a JSON 404 so API clients never receive HTML.
_NON_SPA_EXACT: frozenset[str] = frozenset(
    {"health", "api-info", "docs", "redoc", "openapi.json"}
)

# Mount hashed build assets narrowly (long-cache, correct MIME, range support).
_assets_dir = _static_dir / "assets"
if _assets_dir.is_dir():
    app.mount("/assets", _StaticFiles(directory=str(_assets_dir)), name="assets")
    logger.info("Mounted SPA assets from %s", _assets_dir)


from backend import seo as _seo  # noqa: E402

# /sitemap.xml from the live catalogue; before the catch-all so it wins over the bundled file.
app.include_router(_seo.create_router(lambda: _static_dir))


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str, request: Request) -> Response:
    """History-mode SPA fallback: index.html for app routes, real files verbatim,
    and a JSON 404 for unknown API/framework paths (never HTML)."""
    if full_path == "api" or full_path.startswith("api/") or full_path in _NON_SPA_EXACT:
        raise HTTPException(status_code=404)
    if not _static_dir.is_dir():
        # No bundle (local dev / API-only run): behave like before — 404.
        raise HTTPException(status_code=404)
    candidate = (_static_dir / full_path).resolve()
    # Serve a real bundled file (logo.png, robots.txt, sitemap.xml, favicon, …)
    # only when it stays within the static root (guards against path traversal).
    if (
        full_path
        and candidate.is_file()
        and candidate.is_relative_to(_static_root)
    ):
        return FileResponse(candidate)
    # Waiting-list mode (backend/seo/waiting_list.py): a closed page address goes to the waiting-list page; an open one that is not to be indexed says so in a header.
    gate = _seo.waiting_list_gate(full_path, request.query_params, _static_dir)
    if gate is not None and gate.redirect is not None:
        return RedirectResponse(gate.redirect, status_code=302)
    response = _page(full_path, candidate, request)
    if gate is not None and gate.noindex:
        response.headers["X-Robots-Tag"] = "noindex"
    return response


def _page(full_path: str, candidate: _Path, request: Request) -> Response:
    """The document for an app route: a prerendered page, a server-rendered one, or the shell."""
    # A prerendered page is written to `<path>/index.html`
    # (frontend-public/prerender/build.mjs), so the path resolves to a directory
    # and misses the branch above. Without this the static page would be built
    # and never served, and the route would keep answering with the empty shell.
    if full_path and candidate.is_dir() and candidate.is_relative_to(_static_root):
        prerendered = candidate / "index.html"
        if prerendered.is_file():
            return FileResponse(prerendered)
    # index.html is the prerendered home page, so it answers "/" only. Every other app route gets the shell, which names no canonical URL — the home page's canonical on /diseases/mas would declare it a duplicate of "/". An older bundle without a shell keeps the old behaviour.
    # Every other public page (a disease, its guidelines, doctors, trials) gets the shell with a readable copy rendered from the database, so a crawler, a link preview or a language model sees the page and not an empty document. None means "not a page we render, or the render failed": the plain shell as before.
    rendered = _seo.render_for_path(full_path, request.query_params, _static_dir)
    if rendered is not None:
        return HTMLResponse(rendered)
    shell = _static_dir / "_shell.html"
    if full_path and shell.is_file():
        return FileResponse(shell)
    return FileResponse(_static_dir / "index.html")
