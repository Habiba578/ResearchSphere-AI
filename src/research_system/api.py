
"""FastAPI application for the LangGraph research system."""

from __future__ import annotations

import ipaddress
import logging
import os
import threading
import time
from dotenv import load_dotenv
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .api_schemas import (
    HealthResponse,
    HistoryResponse,
    ResearchRequest,
    ResearchResponse,
    ResumeRequest,
)
from .auth import (
    COOKIE_NAME,
    auth_enabled,
    cookie_settings,
    create_session_token,
    ensure_auth_config,
    require_session,
    require_valid_origin,
    verify_password,
    verify_session_token,
)
from .llm import (
    LLMConfigurationError,
    LLMResponseError,
    OllamaUnavailableError,
)
from .report_pdf import markdown_to_pdf
from .service import ResearchService
from .tools import ToolError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logging.getLogger("research_system").setLevel(logging.INFO)
logger = logging.getLogger(__name__)


LOGIN_ATTEMPTS_LIMIT = 5
LOGIN_ATTEMPTS_WINDOW = 15 * 60

_login_attempts: dict[str, list[float]] = {}
_login_attempts_lock = threading.Lock()


def get_login_client_ip(request: Request) -> str:
    """Trust Cloudflare's client IP header only from a loopback proxy."""
    peer_ip = request.client.host if request.client else "unknown"

    try:
        peer_is_loopback = ipaddress.ip_address(peer_ip).is_loopback
    except ValueError:
        peer_is_loopback = False

    if peer_is_loopback:
        forwarded_ip = request.headers.get(
            "cf-connecting-ip", ""
        ).strip()

        try:
            return str(ipaddress.ip_address(forwarded_ip))
        except ValueError:
            pass

    return peer_ip


def check_login_rate_limit(client_ip: str) -> None:
    """Reject login attempts after five failures within fifteen minutes."""
    now = time.monotonic()
    cutoff = now - LOGIN_ATTEMPTS_WINDOW

    with _login_attempts_lock:
        for ip in list(_login_attempts):
            recent = [
                attempt
                for attempt in _login_attempts[ip]
                if attempt > cutoff
            ]
            if recent:
                _login_attempts[ip] = recent
            else:
                del _login_attempts[ip]

        attempts = _login_attempts.get(client_ip, [])

        if len(attempts) >= LOGIN_ATTEMPTS_LIMIT:
            retry_after = max(
                1,
                int(LOGIN_ATTEMPTS_WINDOW - (now - attempts[0])),
            )
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )


def record_failed_login(client_ip: str) -> None:
    with _login_attempts_lock:
        _login_attempts.setdefault(client_ip, []).append(time.monotonic())


def clear_failed_logins(client_ip: str) -> None:
    with _login_attempts_lock:
        _login_attempts.pop(client_ip, None)


class LoginRequest(BaseModel):
    password: str


def create_app(service: ResearchService | None = None) -> FastAPI:
    """Create an API app, optionally with an injected service."""

    load_dotenv()

    app = FastAPI(
        title="LangGraph Research API",
        description="API for the multi-agent academic research workflow.",
        version="1.0.0",
    )

    app.state.research_service = service

    cors_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_service(request: Request) -> ResearchService:
        """Create the real service lazily, unless one was injected."""
        current = request.app.state.research_service

        if current is None:
            current = ResearchService()
            request.app.state.research_service = current

        return current

    @app.exception_handler(OllamaUnavailableError)
    async def ollama_error_handler(
        request: Request, exc: OllamaUnavailableError
    ):
        return Response(
            content=(
                '{"detail": "Ollama is unavailable. Check that the '
                'server is running and the configured model is installed."}'
            ),
            status_code=503,
            media_type="application/json",
        )

    @app.exception_handler(LLMConfigurationError)
    async def llm_config_error_handler(
        request: Request, exc: LLMConfigurationError
    ):
        return Response(
            content='{"detail": "LLM configuration is incomplete or invalid."}',
            status_code=503,
            media_type="application/json",
        )

    @app.exception_handler(LLMResponseError)
    async def llm_response_error_handler(
        request: Request, exc: LLMResponseError
    ):
        return Response(
            content='{"detail": "The language model returned an unusable response."}',
            status_code=502,
            media_type="application/json",
        )

    @app.exception_handler(ToolError)
    async def tool_error_handler(request: Request, exc: ToolError):
        logger.warning("Research tool failed: %s", exc)
        return Response(
            content='{"detail": "A research tool failed. Check the server logs."}',
            status_code=502,
            media_type="application/json",
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return Response(
            content='{"detail": "Invalid request or workflow decision."}',
            status_code=422,
            media_type="application/json",
        )

    # Public health endpoint
    @app.get("/api/health", response_model=HealthResponse)
    async def health():
        """Return API availability without requiring Ollama."""
        return HealthResponse()

    
    # Public authentication endpoints
    @app.post("/api/auth/login")
    async def login(payload: LoginRequest, request: Request):
        if not auth_enabled():
            raise HTTPException(
                status_code=404,
                detail="Demo login is disabled.",
            )

        ensure_auth_config()
        require_valid_origin(request)

        client_ip = get_login_client_ip(request)
        check_login_rate_limit(client_ip)

        if not verify_password(payload.password):
            record_failed_login(client_ip)
            raise HTTPException(
                status_code=401,
                detail="Incorrect password.",
            )

        clear_failed_logins(client_ip)

        response = JSONResponse({"authenticated": True})
        response.set_cookie(
            value=create_session_token(),
            **cookie_settings(),
        )
        return response

    @app.get("/api/auth/session")
    async def check_session(request: Request):
        if not auth_enabled():
            return {"authenticated": True}

        ensure_auth_config()

        authenticated = verify_session_token(
            request.cookies.get(COOKIE_NAME)
        )

        return {"authenticated": authenticated}

    @app.post("/api/auth/logout")
    async def logout(request: Request):
        if auth_enabled():
            ensure_auth_config()
            require_valid_origin(request)

        response = JSONResponse({"authenticated": False})

        settings = cookie_settings()

        response.delete_cookie(
            key=COOKIE_NAME,
            path="/",
            secure=settings["secure"],
            httponly=True,
            samesite="strict",
        )

        return response
    
    # Protected research endpoints
    @app.post(
        "/api/research",
        response_model=ResearchResponse,
        dependencies=[Depends(require_session)],
    )
    async def start_research(
        payload: ResearchRequest,
        request: Request,
    ):
        """Start a research workflow, pausing for tool approval."""
        research_service = get_service(request)

        thread_id, state = await run_in_threadpool(
            lambda: research_service.start(
                payload.topic,
                instructions=payload.instructions,
            )
        )

        return ResearchResponse(
            thread_id=thread_id,
            state=state,
            pending_interrupt=research_service.pending_interrupt(state),
            waiting_for_review=await run_in_threadpool(
                research_service.is_waiting_for_review,
                thread_id,
            ),
        )

    @app.get(
        "/api/research/{thread_id}",
        response_model=ResearchResponse,
        dependencies=[Depends(require_session)],
    )
    async def get_research(thread_id: str, request: Request):
        """Retrieve a research run by its checkpoint thread ID."""
        research_service = get_service(request)

        state = await run_in_threadpool(
            research_service.reopen,
            thread_id,
        )

        if not state:
            raise HTTPException(
                status_code=404,
                detail="Research session not found.",
            )

        waiting = await run_in_threadpool(
            research_service.is_waiting_for_review,
            thread_id,
        )

        pending = None

        if waiting:
            pending = await run_in_threadpool(
                research_service.pending_interrupt_for_thread,
                thread_id,
            )

        return ResearchResponse(
            thread_id=thread_id,
            state=state,
            pending_interrupt=pending,
            waiting_for_review=waiting,
        )

    @app.post(
        "/api/research/{thread_id}/resume",
        response_model=ResearchResponse,
        dependencies=[Depends(require_session)],
    )
    async def resume_research(
        thread_id: str,
        payload: ResumeRequest,
        request: Request,
    ):
        """Approve or reject the currently paused workflow stage."""
        research_service = get_service(request)

        current_state = await run_in_threadpool(
            research_service.get_state,
            thread_id,
        )

        if not current_state:
            raise HTTPException(
                status_code=404,
                detail="Research checkpoint not found.",
            )

        waiting = await run_in_threadpool(
            research_service.is_waiting_for_review,
            thread_id,
        )

        if not waiting:
            raise HTTPException(
                status_code=409,
                detail="This research run is not waiting for approval.",
            )

        awaiting_tool_approval = (
            current_state.get("tool_approval_status") != "approved"
        )

        if (
            payload.decision == "reject"
            and not awaiting_tool_approval
            and not payload.feedback.strip()
        ):
            raise HTTPException(
                status_code=422,
                detail="Feedback is required when rejecting a draft report.",
            )

        state = await run_in_threadpool(
            research_service.resume,
            thread_id,
            payload.decision,
            payload.feedback,
        )

        return ResearchResponse(
            thread_id=thread_id,
            state=state,
            pending_interrupt=research_service.pending_interrupt(state),
            waiting_for_review=await run_in_threadpool(
                research_service.is_waiting_for_review,
                thread_id,
            ),
        )

    @app.get(
        "/api/history",
        response_model=HistoryResponse,
        dependencies=[Depends(require_session)],
    )
    async def get_history(request: Request, limit: int = 50):
        """List previous research sessions."""
        if limit < 1 or limit > 200:
            raise HTTPException(
                status_code=422,
                detail="Limit must be between 1 and 200.",
            )

        research_service = get_service(request)

        items = await run_in_threadpool(
            research_service.list_history,
            limit,
        )

        return HistoryResponse(
            items=items,
            total=len(items),
        )

    @app.get(
        "/api/research/{thread_id}/report.pdf",
        dependencies=[Depends(require_session)],
    )
    async def download_report(thread_id: str, request: Request):
        """Download the final report as a PDF."""
        research_service = get_service(request)

        state = await run_in_threadpool(
            research_service.reopen,
            thread_id,
        )

        if not state:
            raise HTTPException(
                status_code=404,
                detail="Research session not found.",
            )

        final_report = state.get("final_report", "")

        if not final_report:
            raise HTTPException(
                status_code=404,
                detail="Final report is not available yet.",
            )

        pdf_bytes = await run_in_threadpool(
            lambda: markdown_to_pdf(
                final_report,
                title=state.get("topic", "Research Report"),
            )
        )

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="research-{thread_id}.pdf"'
                )
            },
        )

    return app


# Lazy service initialization prevents Ollama checks at module import.
app = create_app()