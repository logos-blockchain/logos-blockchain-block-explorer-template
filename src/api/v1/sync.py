from dataclasses import asdict

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from node.ingestion import SyncStatus


async def get(request: Request) -> Response:
    # Not syncing when the ingestion never started (e.g. an app built without its lifespan).
    status = getattr(request.app.state, "sync", None) or SyncStatus(syncing=False)
    return JSONResponse(asdict(status))
