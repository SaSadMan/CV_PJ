# ============================================================================
# Inference-сервис: контейнер с YOLO-моделью, отдающий предикции по HTTP.
#
# Архитектура:
#   - Базовый образ без GPU (CPU-инференс). Для GPU замените на nvidia/cuda +
#     pip install torch с индексом ngc.
#   - Веса моделей монтируются из хоста через volume ./models:/app/models:ro
#     (read-only, чтобы случайно не затереть).
#   - Сервер загружает модель лениво (lazy) при первом запросе.
#
# Как добавить новую модель:
#   1. Положите .pt-weights в папку inference/models/<model_name>/
#   2. Перезапустите контейнер — сервер подхватит модель автоматически.
#   3. Вызывайте /predict с параметром model_name.
# ============================================================================
FROM python:3.11-slim

WORKDIR /app

# Системные зависимости для OpenCV (headless, без X11)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*

# Python-зависимости:
#   ultralytics  — YOLOv8 (инференс + дообучение)
#   opencv-headless — чтение изображений без GUI
#   fastapi + uvicorn — HTTP-сервер
RUN pip install --no-cache-dir \
    ultralytics>=8.0.0 \
    opencv-python-headless \
    fastapi==0.110.0 \
    uvicorn[standard]==0.27.0

# Копируем весь код: сервер, регистр моделей, модуль обучения
COPY server.py model_manager.py training.py __init__.py .

# Папка для весов моделей (создадим, чтобы Docker не ругался)
# На хосте будет переопределена volume-маппингом
RUN mkdir -p /app/models

EXPOSE 8905

# Запускаем сервер:
#   --weights указывает на «дефолтную» модель (YOLOv8 nano внутри контейнера /app/models/yolo8_nano/best.pt)
#   --host 0.0.0.0 — чтобы контейнер был доступен из сети Docker Compose
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8905"]
