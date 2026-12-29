"""Routing and base-path handling of the assembled app (no node, no lifespan)."""

import sqlite3
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.responses import StreamingResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app import CompressionMiddleware, create_app
from core.settings import Settings
from db import Database
from node.ingestion import SyncStatus


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(base_path="/web/explorer"))
    app.state.db = Database(str(tmp_path / "test.db"))
    # TestClient runs the app on another thread; the explorer itself is single-threaded.
    app.state.db.conn = sqlite3.connect(str(tmp_path / "test.db"), check_same_thread=False)
    app.state.notifier = SimpleNamespace()
    return TestClient(app)  # no `with`: the lifespan (node sync) does not run


def test_api_routes_match_with_and_without_the_prefix(client):
    # The deployment's nginx forwards the prefixed path unchanged; direct access has no prefix.
    assert client.get("/web/explorer/api/v1/").json() == {"version": "1"}
    assert client.get("/api/v1/").json() == {"version": "1"}
    assert client.get("/web/explorer/api/v1/blocks/list").json()["total_count"] == 0


def test_sync_status_is_served_and_defaults_to_not_syncing(client):
    assert client.get("/web/explorer/api/v1/sync").json() == {"syncing": False, "phase": None, "done": 0, "total": 0}
    client.app.state.sync = SyncStatus(phase="walk", done=5, total=10)
    assert client.get("/api/v1/sync").json() == {"syncing": True, "phase": "walk", "done": 5, "total": 10}


def test_spa_is_served_with_the_prefix_as_base_href(client):
    html = client.get("/web/explorer/blocks/abc").text
    assert '<base href="/web/explorer/" />' in html


def test_static_files_are_revalidated(client):
    first = client.get("/web/explorer/static/app.js")
    assert first.headers["cache-control"] == "no-cache"
    again = client.get("/web/explorer/static/app.js", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304


def test_spa_preloads_every_app_module(client):
    html = client.get("/web/explorer/").text
    for module in ("static/app.js", "static/pages/Home.js", "static/lib/live.js"):
        assert f'<link rel="modulepreload" href="{module}" />' in html
        assert client.get(f"/web/explorer/{module}").status_code == 200
    assert html.count('href="static/vendor/preact/preact.module.js"') == 1


def test_unknown_api_and_static_paths_are_404_not_spa(client):
    assert client.get("/web/explorer/api/v1/nope").status_code == 404
    assert client.get("/web/explorer/api/v1/nope").json() == {"detail": "Not Found"}
    assert client.get("/static/nope.js").status_code == 404


def test_bad_query_parameters_are_400(client):
    response = client.get("/api/v1/blocks/list?page-size=abc")
    assert response.status_code == 400
    assert "page-size" in response.json()["detail"]


def test_responses_are_gzipped_but_streams_are_not(client):
    page = client.get("/web/explorer/", headers={"Accept-Encoding": "gzip"})
    assert page.headers["content-encoding"] == "gzip"
    script = client.get("/web/explorer/static/app.js", headers={"Accept-Encoding": "gzip"})
    assert script.headers["content-encoding"] == "gzip"

    async def lines(_request):
        return StreamingResponse(iter([b"{}\n" * 1000]), media_type="application/x-ndjson")

    streams = TestClient(CompressionMiddleware(Starlette(routes=[Route("/api/v1/blocks/stream", lines)])))
    response = streams.get("/api/v1/blocks/stream", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in response.headers
