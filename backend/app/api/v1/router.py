"""
API Router v1 - Groups all endpoint routers under /api/v1
"""
from fastapi import APIRouter

from app.api.v1.endpoints import auth, admin, expert, tasks, user

# Создаём главный роутер для версии v1
api_router = APIRouter()

# Подключаем группы эндпоинтов с префиксами
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
api_router.include_router(expert.router, prefix="/expert", tags=["Expert"])
api_router.include_router(user.router, prefix="/user", tags=["User"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["Tasks"])