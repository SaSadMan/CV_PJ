FROM python:3.11-slim

WORKDIR /app

# System dependencies: curl for healthcheck, libgl for OpenCV/YOLO
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*

# Python dependencies
RUN pip install --no-cache-dir \
    fastapi==0.110.0 uvicorn[standard]==0.27.0 \
    pydantic==2.6.1 pydantic-settings==2.1.0 \
    sqlalchemy[asyncio]==2.0.25 asyncpg==0.29.0 alembic==1.13.0 \
    redis==5.0.1 celery==5.3.6 \
    python-jose[cryptography]==3.3.0 passlib[bcrypt]==1.7.4 bcrypt==4.0.1 \
    httpx==0.27.0 python-multipart==0.0.9 \
    ultralytics>=8.0.0 opencv-python-headless

COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]