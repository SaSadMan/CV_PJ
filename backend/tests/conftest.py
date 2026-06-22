"""Shared fixtures for all tests.

Uses a temporary file-based SQLite database (async via aiosqlite) so tests
run without a PostgreSQL container. Celery tasks and the inference HTTP
client are patched to keep everything in-process.
"""
from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch


# Patch asyncio.run so Celery tasks that call asyncio.run() inside an
# already-running event loop (pytest-asyncio) don't crash.
_original_asyncio_run = asyncio.run


def _smart_asyncio_run(coro, *, debug=False):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return _original_asyncio_run(coro, debug=debug)
    # Already inside a running loop — run the coro in a thread with its own loop
    result = [None]
    exception = [None]

    def _run_in_thread():
        try:
            result[0] = asyncio.run(coro, debug=debug)
        except Exception as e:
            exception[0] = e

    t = threading.Thread(target=_run_in_thread, daemon=True)
    t.start()
    t.join()
    if exception[0]:
        raise exception[0]
    return result[0]


asyncio.run = _smart_asyncio_run

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport

from app.core.security import create_access_token, get_password_hash
from app.db.base import Base
from app.main import app
from app.worker.celery_app import celery_app

# ---------------------------------------------------------------------------
# Database: file-based SQLite for speed, no external PG needed
# ---------------------------------------------------------------------------

_db_file = tempfile.mktemp(suffix=".db")

from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Tell SQLite how to compile PostgreSQL JSONB columns as JSON
@compiles(JSONB, "sqlite")
def compile_jsonb(element, dialect, **kw):
    return "JSON"

_test_engine = create_async_engine(
    f"sqlite+aiosqlite:///{_db_file}",
    echo=False,
    connect_args={"check_same_thread": False},
)
_test_session_factory = async_sessionmaker(
    _test_engine, class_=AsyncSession, expire_on_commit=False
)


async def _override_get_db():
    async with _test_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()


from app.db import session as _session_mod

app.dependency_overrides[_session_mod.get_db] = _override_get_db


# Patch the session factory used by Celery tasks (they import it directly,
# bypassing FastAPI dependency injection) so they hit our test DB.
_session_mod.async_session = _test_session_factory


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function", autouse=True)
async def setup_db():
    """Create all tables before each test, drop after."""
    async with _test_engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            await conn.run_sync(table.create, checkfirst=True)
    yield
    async with _test_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.run_sync(table.drop, checkfirst=True)


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """Provide a clean AsyncSession for the test."""
    async with _test_session_factory() as session:
        yield session


@pytest.fixture
def admin_token():
    """JWT token for an admin user."""
    return create_access_token(
        data={"sub": "admin", "sub_id": 1, "role": "admin"},
    )


@pytest.fixture
def expert_token():
    """JWT token for an expert user."""
    return create_access_token(
        data={"sub": "expert1", "sub_id": 2, "role": "expert"},
    )


@pytest.fixture
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest_asyncio.fixture(scope="function")
async def admin_user(db_session):
    """Seed an admin user into the test DB."""
    from app.db.models.user import User

    user = User(
        username="admin",
        email="admin@test.local",
        hashed_password=get_password_hash("admin123"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture(scope="function")
async def expert_user(db_session):
    """Seed an expert user into the test DB."""
    from app.db.models.user import User

    user = User(
        username="expert1",
        email="expert1@test.local",
        hashed_password=get_password_hash("expert123"),
        role="expert",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def client(admin_token):
    """Synchronous TestClient for the FastAPI app."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    with TestClient(app, base_url="http://testserver", headers=headers) as c:
        yield c


@pytest_asyncio.fixture
async def async_client(admin_token):
    """Async httpx client for the FastAPI app."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {admin_token}"}
    async with AsyncClient(transport=transport, base_url="http://testserver", headers=headers) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Celery / Inference mocks — applied per-test so tasks don't hit Redis
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_celery_delay():
    """Replace .delay() on celery tasks with a callable that collects args."""
    dispatched = []

    def _capture_delay(*args, **kwargs):
        dispatched.append({"args": args, "kwargs": kwargs})
        mock_result = MagicMock()
        mock_result.id = "mock-task-id"
        return mock_result

    patched_tasks = []
    for task_name in celery_app.tasks:
        if task_name.startswith("app.worker"):
            task_obj = celery_app.tasks[task_name]
            if hasattr(task_obj, "delay"):
                patched_tasks.append((task_obj, task_obj.delay))
                task_obj.delay = _capture_delay

    yield dispatched

    for task_obj, original in patched_tasks:
        task_obj.delay = original


@pytest.fixture
def mock_inference_service():
    """Mock the inference HTTP calls made by Celery tasks."""
    inference_responses = {
        "/predict": {
            "detections": [
                {"label": "oil_spill", "confidence": 0.92, "bbox": [100, 200, 300, 400]},
            ],
            "inference_time_sec": 0.05,
            "model_name": "yolo8_nano",
        },
    }
    training_jobs = {}
    job_counter = [0]

    def _next_job_id():
        job_counter[0] += 1
        return f"job-{job_counter[0]}"

    with patch("httpx.post") as mock_post, patch("httpx.get") as mock_get:
        def _post_side_effect(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.raise_for_status = MagicMock()

            if "/train/fine_tune" in (url or ""):
                job_id = _next_job_id()
                training_jobs[job_id] = {
                    "status": "completed",
                    "model_name": kwargs.get("json", {}).get("new_model_name", "test-model"),
                    "weights_path": f"/app/models/test-model/best.pt",
                    "metrics": {"box_map": 0.85},
                }
                mock_resp.json.return_value = {"job_id": job_id, "status": "queued"}
            elif "/predict" in (url or ""):
                mock_resp.json.return_value = inference_responses["/predict"]
            else:
                mock_resp.json.return_value = {}

            return mock_resp

        def _get_side_effect(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.raise_for_status = MagicMock()

            if "/status" in (url or ""):
                job_id = url.split("/")[-2] if "/" in url else "job-1"
                job_data = training_jobs.get(job_id, {"status": "completed"})
                mock_resp.json.return_value = job_data
            else:
                mock_resp.json.return_value = {}

            return mock_resp

        mock_post.side_effect = _post_side_effect
        mock_get.side_effect = _get_side_effect

        yield {
            "responses": inference_responses,
            "jobs": training_jobs,
            "next_job_id": _next_job_id,
        }
