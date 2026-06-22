from fastapi import APIRouter

router = APIRouter()

@router.get("/")
async def tasks_root():
    return {"status": "tasks endpoints ready"}