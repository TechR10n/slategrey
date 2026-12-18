"""Unified FastAPI application mounting Stateless MCP (`/mcp`) and A2A 1.0.0 (`/a2a/<role>`)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI

from slategrey.agents.gateway import UnityGatewayModelAdapter
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.observability.tracing import TraceRegistry
from slategrey.server.a2a_server import A2ARoleExecutor, build_a2a_router
from slategrey.server.mcp_server import StatelessMCPToolkit, build_mcp_router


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
    d_root = data_root or (repo_root / "data")
    o_root = outputs_root or (repo_root / "outputs")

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
        title="Slate Grey Capital — PE Day-1 Portfolio Accelerator",
        version="1.0.0",
        description="Stateless Streamable HTTP MCP (/mcp) + A2A 1.0.0 Role Servers (/a2a/<role>)",
    )
    app.include_router(build_mcp_router(toolkit))
    app.include_router(build_a2a_router(executor))

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "mcp": "/mcp", "a2a": "/a2a/<role>"}

    return SlateGreyRuntime(
        app=app,
        lakehouse=lakehouse,
        mcp_toolkit=toolkit,
        a2a_executor=executor,
        model_adapter=adapter,
        tracers=tracers,
    )
