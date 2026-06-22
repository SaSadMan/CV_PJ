"""YOLOv8 inference service — runs detection on image files."""
import logging
import os
import time

import cv2

logger = logging.getLogger(__name__)


class YOLOService:
    """Wraps ultralytics YOLOv8 for async-compatible inference.

    The underlying ultralytics model runs on a threadpool to avoid
    blocking the FastAPI event loop (called from admin endpoint).
    """

    def __init__(self, weights_path: str = "data/weights/best.pt"):
        self._weights_path = weights_path
        self._model = None

    def _load_model(self):
        """Lazy-load the YOLO model on first call."""
        if self._model is not None:
            return self._model

        if not os.path.exists(self._weights_path):
            raise FileNotFoundError(
                f"YOLO weights not found at {self._weights_path}. "
                "Place best.pt in the data/weights/ directory."
            )

        from ultralytics import YOLO

        logger.info("Loading YOLO model from %s", self._weights_path)
        self._model = YOLO(self._weights_path)
        logger.info("YOLO model loaded successfully")
        return self._model

    @staticmethod
    def _read_image(image_path: str) -> "numpy.ndarray | None":
        """Read an image file via OpenCV."""
        if not os.path.exists(image_path):
            logger.warning("Image file not found: %s", image_path)
            return None

        image = cv2.imread(image_path)
        if image is None:
            logger.error("Failed to read image: %s", image_path)
            return None

        return image

    async def run_inference(self, image_path: str) -> list[dict]:
        """Run YOLO detection on *image_path*.

        Returns a list of detection dicts:
            [{"label": str, "confidence": float, "bbox": [x1, y1, x2, y2]}, ...]
        """
        import asyncio

        model = self._load_model()
        image = self._read_image(image_path)

        if image is None:
            return []

        def _predict() -> list[dict]:
            results = model(image, conf=0.25, verbose=False)
            detections: list[dict] = []

            for r in results:
                boxes = r.boxes
                if boxes is None:
                    continue
                for box in boxes:
                    cls_id = int(box.cls[0])
                    label = r.names.get(cls_id, str(cls_id))
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    detections.append(
                        {
                            "label": label,
                            "confidence": round(conf, 4),
                            "bbox": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                        }
                    )
            return detections

        detections = await asyncio.to_thread(_predict)
        logger.info("Inference on %s: %d detections", image_path, len(detections))
        return detections


# Singleton shared across the app
yolo_service = YOLOService()
