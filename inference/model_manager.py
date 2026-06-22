"""
Регистр моделей: загружает, кэширует и предоставляет доступ к YOLO-весам.

Архитектура:
  - Модели хранятся в папке /app/models/<model_name>/best.pt
  - Загрузка ленивая: модель подхватывается при первом запросе
  - register_model() позволяет динамически добавить новую модель
    (например, после дообучения — новый .pt файл появляется в models/)

Для добавления новой модели:
  1. Положите weights в /app/models/<model_name>/best.pt
  2. Вызовите POST /models/register?name=<model_name>
     или модель подхватится автоматически при первом /predict
"""
import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Дефолтная директория где лежат веса (переопределяется через env MODEL_DIR)
_MODEL_DIR_DEFAULT = Path(__file__).resolve().parent / "models"
MODEL_DIR = os.getenv("MODEL_DIR", str(_MODEL_DIR_DEFAULT))


class ModelManager:
    """Управляет загрузкой и кэшированием моделей в памяти процесса."""

    def __init__(self, model_dir: str = MODEL_DIR):
        self._model_dir = Path(model_dir)
        # Кэш загруженных моделей: {model_name: YOLO_instance}
        self._cache: dict[str, Optional[object]] = {}

    def _load(self, model_name: str):
        """Загрузить модель из файла best.pt в папке model_name."""
        weights_path = self._model_dir / model_name / "best.pt"
        if not weights_path.exists():
            raise FileNotFoundError(
                f"Weights not found: {weights_path}. "
                f"Place best.pt in models/{model_name}/ directory."
            )
        from ultralytics import YOLO

        logger.info("Loading model '%s' from %s", model_name, weights_path)
        model = YOLO(str(weights_path))
        self._cache[model_name] = model
        logger.info("Model '%s' loaded successfully", model_name)
        return model

    def get(self, model_name: str):
        """Получить модель по имени (загрузит если ещё не в кэше)."""
        if model_name not in self._cache or self._cache[model_name] is None:
            return self._load(model_name)
        return self._cache[model_name]

    def register(self, model_name: str) -> bool:
        """
        Зарегистрировать модель — проверить что веса существуют.
        Не загружает в память, просто валидирует путь.
        """
        weights_path = self._model_dir / model_name / "best.pt"
        if weights_path.exists():
            logger.info("Registered model '%s' at %s", model_name, weights_path)
            return True
        return False

    def list_available(self) -> list[dict]:
        """Вернуть список всех доступных моделей (по папкам в MODEL_DIR)."""
        models = []
        model_dir_path = Path(self._model_dir)
        if not model_dir_path.exists():
            return models
        for name_dir in model_dir_path.iterdir():
            if name_dir.is_dir() and (name_dir / "best.pt").exists():
                models.append({
                    "name": name_dir.name,
                    "weights": str(name_dir / "best.pt"),
                })
        return models

    def clear(self, model_name: str | None = None):
        """
        Очистить кэш модели из памяти (чтобы перезагрузить с диска).
        Если model_name=None — очистить весь кэш.
        """
        if model_name:
            self._cache.pop(model_name, None)
            logger.info("Cleared model '%s' from cache", model_name)
        else:
            self._cache.clear()
            logger.info("Cleared all models from cache")


# Singleton — один регистр на весь процесс
model_manager = ModelManager()
