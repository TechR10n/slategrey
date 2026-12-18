"""Unified FastAPI application mounting Stateless MCP (`/mcp`) and A2A 1.0.0 (`/a2a/<role>`)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from slategrey.agents.gateway import UnityGatewayModelAdapter
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.observability.tracing import TraceRegistry
from slategrey.server.a2a_server import (
    A2A_PROTOCOL_VERSION,
    ROLE_NAMES,
    A2ARoleExecutor,
    build_a2a_router,
    build_agent_card,
)
from slategrey.server.mcp_server import (
    MCP_PROTOCOL_VERSION,
    StatelessMCPToolkit,
    build_mcp_router,
)
from slategrey.server.ui_api import build_ui_router


@dataclass
class SlateGreyRuntime:
    app: FastAPI
    lakehouse: LakehouseCatalog
    mcp_toolkit: StatelessMCPToolkit
    a2a_executor: A2ARoleExecutor
    model_adapter: UnityGatewayModelAdapter
    tracers: TraceRegistry


def create_app(
    *,
    db_path: Path | str = ".slategrey_local.db",
    data_root: Path | None = None,
    outputs_root: Path | None = None,
    model_adapter: UnityGatewayModelAdapter | None = None,
) -> SlateGreyRuntime:
    """Create the FastAPI app with stateless `/mcp` and `/a2a/<role>` endpoints."""
    repo_root = Path(__file__).resolve().parents[3]
    d_root = data_root or Path(os.environ.get("SLATEGREY_DATA_ROOT", str(repo_root / "data")))
    o_root = outputs_root or Path(
        os.environ.get("SLATEGREY_OUTPUTS_ROOT", str(repo_root / "outputs"))
    )

    lakehouse = LakehouseCatalog(db_path)
    tracers = TraceRegistry()
    adapter = model_adapter or UnityGatewayModelAdapter()
    toolkit = StatelessMCPToolkit(
        lakehouse=lakehouse,
        data_root=d_root,
        outputs_root=o_root,
        tracers=tracers,
    )
    executor = A2ARoleExecutor(
        lakehouse=lakehouse,
        mcp_toolkit=toolkit,
        model_adapter=adapter,
        tracers=tracers,
    )

    app = FastAPI(
        title="Slate Grey Capital — PE Post-Close Portfolio Accelerator",
        version="1.0.0",
        description="Editorial 4-Step VP Databricks App + Stateless MCP (/mcp) + A2A 1.0.0 Role Servers (/a2a/<role>)",
    )
    app.include_router(build_mcp_router(toolkit))
    app.include_router(build_a2a_router(executor))

    runtime = SlateGreyRuntime(
        app=app,
        lakehouse=lakehouse,
        mcp_toolkit=toolkit,
        a2a_executor=executor,
        model_adapter=adapter,
        tracers=tracers,
    )
    app.include_router(build_ui_router(runtime))

    static_dir = Path(__file__).resolve().parent / "static"
    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="ui-assets")

    @app.get("/api/status")
    async def api_status() -> dict[str, object]:
        return {
            "service": "slategrey-pe-accelerator",
            "status": "ok",
            "ui_ready": (static_dir / "index.html").exists(),
            "mcp_endpoint": "/mcp",
            "mcp_protocol_version": MCP_PROTOCOL_VERSION,
            "a2a_protocol_version": A2A_PROTOCOL_VERSION,
            "agent_cards": [f"/a2a/{r}/.well-known/agent-card.json" for r in ROLE_NAMES],
        }

    @app.api_route("/", methods=["GET", "HEAD"], response_model=None)
    @app.api_route("/engineer", methods=["GET", "HEAD"], response_model=None)
    @app.api_route("/engineer/", methods=["GET", "HEAD"], response_model=None)
    async def root() -> FileResponse | dict[str, object]:
        index_html = static_dir / "index.html"
        if index_html.exists():
            return FileResponse(
                index_html,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return {
            "service": "slategrey-pe-accelerator",
            "status": "ok",
            "mcp_endpoint": "/mcp",
            "mcp_protocol_version": MCP_PROTOCOL_VERSION,
            "a2a_protocol_version": A2A_PROTOCOL_VERSION,
            "agent_cards": [f"/a2a/{r}/.well-known/agent-card.json" for r in ROLE_NAMES],
        }

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "mcp": "/mcp", "a2a": "/a2a/<role>"}

    @app.get("/.well-known/agent-card.json")
    async def root_agent_card(request: Request) -> JSONResponse:
        """Directory card indexing the 4 A2A 1.0.0 role agent cards."""
        base = str(request.base_url).rstrip("/")
        cards = {r: build_agent_card(r, base_url=base).model_dump() for r in ROLE_NAMES}
        return JSONResponse(
            headers={"A2A-Version": A2A_PROTOCOL_VERSION},
            content={
                "name": "Slate Grey Capital — PE Post-Close Portfolio Accelerator",
                "description": "Multi-agent PE onboarding accelerator hosting 4 A2A 1.0.0 role servers and a stateless MCP server.",
                "version": A2A_PROTOCOL_VERSION,
                "supportedInterfaces": [
                    {
                        "url": f"{base}/a2a/{r}",
                        "protocolBinding": "JSONRPC",
                        "protocolVersion": A2A_PROTOCOL_VERSION,
                    }
                    for r in ROLE_NAMES
                ],
                "capabilities": {
                    "streaming": False,
                    "pushNotifications": False,
                    "stateTransitionHistory": True,
                },
                "skills": [skill for c in cards.values() for skill in c["skills"]],
                "roles": list(ROLE_NAMES),
            },
        )

    return runtime


def _create_default_asgi_app() -> FastAPI:
    """Module-level ASGI app entrypoint for `uvicorn slategrey.server.app:app` (Databricks Apps)."""
    db_path = os.environ.get("SLATEGREY_DB_PATH", "/tmp/slategrey_app.db")
    return create_app(db_path=db_path).app


app = _create_default_asgi_app()
