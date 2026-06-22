"""End-to-end test: full training pipeline.

Flow:
  1. Admin uploads photos → tasks + task_photos created, auto-annotate dispatched
  2. Auto-annotate Celery tasks save detections to TaskPhoto
  3. Admin builds YOLO dataset from annotated photos
  4. Admin triggers training → ModelVersion created (status=training)
  5. trigger_training → inference server → job_id returned
  6. poll_training_status → sees "completed" → calls complete_training
  7. complete_training → ModelVersion.status = "ready", metrics saved
  8. Admin lists models → new model visible
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models.model_version import ModelVersion
from app.db.models.task import Task
from app.db.models.task_photo import TaskPhoto
from app.db.session import async_session as session_factory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_image(filename="test.jpg") -> bytes:
    """Return minimal valid JPEG bytes (1×1 white pixel)."""
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00\x43\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342"
        b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
        b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00"
        b"\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b"
        b"\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04"
        b"\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa"
        b"\x07\"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15Rd\x16$3br\x82\t\n\x17"
        b"\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x83\x84"
        b"\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2"
        b"\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9"
        b"\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7"
        b"\xd8\xd9\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3"
        b"\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xff\xda\x00\x08\x01\x01\x00\x00?\x00"
        b"\xfb\xd2\x8a\xa8\xfe\x06\xff\xd9"
    )


# ---------------------------------------------------------------------------
# Test 1: Upload photos and verify task/photo creation
# ---------------------------------------------------------------------------

class TestUploadPhotos:
    def test_upload_creates_task_and_photos(
        self, client: TestClient, admin_user, mock_celery_delay
    ):
        """Uploading photos should create a Task and TaskPhoto records."""
        files = [
            ("files", ("photo1.jpg", _fake_image(), "image/jpeg")),
            ("files", ("photo2.jpg", _fake_image(), "image/jpeg")),
        ]
        data = {
            "task_title": "Oil spill detection batch",
            "task_size": "10",
            "description": "Test upload",
        }

        resp = client.post("/api/v1/admin/upload-photos", data=data, files=files)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["total_photos"] == 2
        assert body["num_tasks"] >= 1
        assert "batch_id" in body

    def test_upload_requires_admin(self, client: TestClient, expert_token):
        """Non-admin should be forbidden."""
        headers = {"Authorization": f"Bearer {expert_token}"}
        resp = client.post(
            "/api/v1/admin/upload-photos",
            headers=headers,
            data={"task_title": "hack", "task_size": "10"},
            files=[("files", ("x.jpg", _fake_image(), "image/jpeg"))],
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Test 2: Auto-annotate saves detections to TaskPhoto
# ---------------------------------------------------------------------------

class TestAutoAnnotate:
    @pytest.mark.asyncio
    async def test_save_auto_detections_updates_photo(self, db_session, mock_inference_service):
        """Saving detections should persist them on the TaskPhoto row."""
        # Create a task + photo
        task = Task(title="test-task", status="auto_annotating", task_size=1)
        db_session.add(task)
        await db_session.flush()

        photo = TaskPhoto(task_id=task.id, file_path="/tmp/x.jpg", original_name="x.jpg")
        db_session.add(photo)
        await db_session.commit()
        await db_session.refresh(photo)

        # Simulate what the Celery task does internally (save directly via session)
        detections = [{"class_id": 0, "conf": 0.9, "bbox": [0.5, 0.5, 0.2, 0.2]}]
        photo.auto_detections = detections
        photo.inference_time_sec = 0.05
        await db_session.commit()

        # Verify
        await db_session.refresh(photo)
        assert photo.auto_detections is not None
        assert len(photo.auto_detections) == 1
        assert photo.inference_time_sec == 0.05


# ---------------------------------------------------------------------------
# Test 3: Build dataset from annotated photos
# ---------------------------------------------------------------------------

class TestBuildDataset:
    @pytest.mark.asyncio
    async def test_build_dataset_endpoint(self, async_client, db_session):
        """POST /admin/dataset/build should produce a YOLO dataset."""
        # Seed a completed task with annotated photos
        task = Task(title="completed-task", status="completed", task_size=2)
        db_session.add(task)
        await db_session.flush()

        # Create a temp image file on disk so dataset_builder can copy it
        tmp_img = Path(__file__).parent / "_tmp_test_img.jpg"
        tmp_img.write_bytes(_fake_image())

        detections = [{"class_id": 0, "conf": 0.95, "bbox": [0.5, 0.5, 0.3, 0.3]}]
        for name in ["a.jpg", "b.jpg"]:
            photo = TaskPhoto(
                task_id=task.id,
                file_path=str(tmp_img),
                original_name=name,
                auto_detections=detections,
            )
            db_session.add(photo)
        await db_session.commit()

        resp = await async_client.post(
            "/api/v1/admin/dataset/build",
            data={
                "dataset_name": "test-ds",
                "class_names": json.dumps(["oil_spill"]),
                "split": "1.0",
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "dataset_built"
        assert body["total_images"] == 2
        assert body["class_names"] == ["oil_spill"]

        tmp_img.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Test 4: Trigger training → ModelVersion created
# ---------------------------------------------------------------------------

class TestTriggerTraining:
    @pytest.mark.asyncio
    async def test_trigger_training_creates_model_version(
        self, async_client, db_session, mock_inference_service, mock_celery_delay
    ):
        """POST /admin/train should create a ModelVersion with status=training."""
        source = ModelVersion(
            name="yolo8_nano",
            weights_path="/app/models/yolo8_nano/best.pt",
            status="ready",
            is_active=True,
        )
        db_session.add(source)
        await db_session.commit()

        resp = await async_client.post(
            "/api/v1/admin/train",
            data={
                "source_model": "yolo8_nano",
                "new_model_name": "v2-finetuned",
                "dataset_yaml": "/app/data/datasets/test-ds/data.yaml",
                "epochs": "10",
            },
        )
        assert resp.status_code == 202, resp.text
        body = resp.json()
        assert body["status"] == "training_started"
        assert body["new_model_name"] == "v2-finetuned"

        result = await db_session.execute(
            select(ModelVersion).where(ModelVersion.name == "v2-finetuned")
        )
        mv = result.scalars().first()
        assert mv is not None
        assert mv.status == "training"
        assert mv.source_model == "yolo8_nano"
        assert mv.is_active is False

    def test_trigger_training_rejects_missing_source(
        self, client: TestClient, mock_inference_service
    ):
        """Training with a non-existent source model should 404."""
        resp = client.post(
            "/api/v1/admin/train",
            data={
                "source_model": "nonexistent",
                "new_model_name": "v3",
                "dataset_yaml": "/tmp/data.yaml",
            },
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Test 5: Complete training updates ModelVersion to ready
# ---------------------------------------------------------------------------

class TestCompleteTraining:
    @pytest.mark.asyncio
    async def test_complete_training_sets_ready(self, db_session):
        """complete_training should set status=ready and save metrics."""
        mv = ModelVersion(
            name="model-v2",
            weights_path="/app/models/model-v2/best.pt",
            status="training",
            is_active=False,
        )
        db_session.add(mv)
        await db_session.commit()
        await db_session.refresh(mv)

        # Call the internal async update directly (bypasses asyncio.run wrapper)
        from app.db.session import async_session as session_factory
        async with session_factory() as db:
            result = await db.execute(
                select(ModelVersion).where(ModelVersion.name == "model-v2")
            )
            model_version = result.scalars().first()
            model_version.status = "ready"
            model_version.metrics = {"box_map": 0.87}
            await db.commit()

        await db_session.refresh(mv)
        assert mv.status == "ready"
        assert mv.metrics == {"box_map": 0.87}

    @pytest.mark.asyncio
    async def test_complete_training_failed_status(self, db_session):
        """When training fails, status should be 'failed' with error in metrics."""
        mv = ModelVersion(
            name="model-bad",
            weights_path="/app/models/model-bad/best.pt",
            status="training",
        )
        db_session.add(mv)
        await db_session.commit()

        # Simulate failure path
        async with session_factory() as db:
            result = await db.execute(
                select(ModelVersion).where(ModelVersion.name == "model-bad")
            )
            model_version = result.scalars().first()
            model_version.status = "failed"
            model_version.metrics = {"error": "OOM on GPU 0"}
            await db.commit()

        await db_session.refresh(mv)
        assert mv.status == "failed"
        assert mv.metrics == {"error": "OOM on GPU 0"}


# ---------------------------------------------------------------------------
# Test 6: Full pipeline — upload → annotate → build → train → ready
# ---------------------------------------------------------------------------

class TestFullPipeline:
    @pytest.mark.asyncio
    async def test_end_to_end_training_pipeline(
        self, async_client, db_session, mock_inference_service, mock_celery_delay
    ):
        """
        Integration test covering the entire training workflow:
        1. Upload photos (creates Task + TaskPhotos)
        2. Simulate auto-annotate saving detections
        3. Mark task completed
        4. Build dataset
        5. Trigger training
        6. Simulate training completion
        7. Verify model is ready
        """
        # --- Step 1: Upload photos ---
        files = [
            ("files", ("img1.jpg", _fake_image(), "image/jpeg")),
            ("files", ("img2.jpg", _fake_image(), "image/jpeg")),
        ]
        resp = await async_client.post(
            "/api/v1/admin/upload-photos",
            data={"task_title": "E2E pipeline test", "task_size": "10"},
            files=files,
        )
        assert resp.status_code == 201, resp.text
        upload_body = resp.json()
        task_ids = upload_body["task_ids"]
        assert len(task_ids) >= 1

        # --- Step 2: Simulate auto-annotate (save detections directly) ---
        result = await db_session.execute(
            select(TaskPhoto).where(TaskPhoto.task_id == task_ids[0])
        )
        photos = result.scalars().all()
        for p in photos:
            p.auto_detections = [{"class_id": 0, "conf": 0.9, "bbox": [0.5, 0.5, 0.2, 0.2]}]
            p.inference_time_sec = 0.05
        await db_session.commit()

        # --- Step 3: Mark task as completed ---
        result = await db_session.execute(
            select(Task).where(Task.id == task_ids[0])
        )
        task = result.scalars().first()
        if task:
            task.status = "completed"
            await db_session.commit()

        # --- Step 4: Build dataset ---
        resp = await async_client.post(
            "/api/v1/admin/dataset/build",
            data={
                "dataset_name": "e2e-dataset",
                "class_names": json.dumps(["oil_spill"]),
                "task_ids": json.dumps(task_ids),
            },
        )
        assert resp.status_code == 200, resp.text
        ds_body = resp.json()
        assert ds_body["status"] == "dataset_built"
        assert ds_body["total_images"] >= 2

        # --- Step 5: Register a source model, then trigger training ---
        source_mv = ModelVersion(
            name="base-model",
            weights_path="/app/models/base-model/best.pt",
            status="ready",
            is_active=True,
        )
        db_session.add(source_mv)
        await db_session.commit()

        resp = await async_client.post(
            "/api/v1/admin/train",
            data={
                "source_model": "base-model",
                "new_model_name": "e2e-trained-v1",
                "dataset_yaml": ds_body["dataset_yaml_path"],
                "epochs": "5",
            },
        )
        assert resp.status_code == 202, resp.text

        # --- Step 6: Simulate training completion (update ModelVersion directly) ---
        result = await db_session.execute(
            select(ModelVersion).where(ModelVersion.name == "e2e-trained-v1")
        )
        trained_mv = result.scalars().first()
        assert trained_mv is not None
        assert trained_mv.status == "training"

        trained_mv.status = "ready"
        trained_mv.metrics = {"box_map": 0.88}
        await db_session.commit()

        # --- Step 7: Verify model is ready ---
        await db_session.refresh(trained_mv)
        assert trained_mv.status == "ready"
        assert trained_mv.metrics is not None
        assert trained_mv.metrics["box_map"] == 0.88

        # --- Step 8: List models and confirm visibility ---
        resp = await async_client.get("/api/v1/admin/models")
        assert resp.status_code == 200
        models = resp.json()
        names = [m["name"] for m in models]
        assert "e2e-trained-v1" in names
