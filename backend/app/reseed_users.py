"""Force reseed: delete existing users and create fresh ones with proper bcrypt hashes."""
import asyncio
import sys

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.models.user import User
from app.db.models.task import Task
from app.db.models.annotation import Annotation
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker


async def reseed() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    Session: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False
    )

    async with Session() as session:
        # Delete dependent records first (foreign key order)
        await session.execute(delete(Annotation))
        await session.execute(delete(Task))
        await session.execute(delete(User))
        await session.commit()
        print("Deleted all existing users, tasks, and annotations.")

        admin = User(
            username="admin",
            email="admin@petrocv.local",
            hashed_password=get_password_hash("admin123"),
            role="admin",
            is_active=True,
        )
        expert = User(
            username="expert",
            email="expert@petrocv.local",
            hashed_password=get_password_hash("expert123"),
            role="expert",
            is_active=True,
        )

        session.add(admin)
        session.add(expert)
        await session.commit()

        await session.refresh(admin)
        await session.refresh(expert)

        print(f"Created admin (id={admin.id}) with bcrypt hash: {admin.hashed_password[:30]}...")
        print(f"Created expert (id={expert.id}) with bcrypt hash: {expert.hashed_password[:30]}...")

        # Verify passwords work
        from app.core.security import verify_password
        assert verify_password("admin123", admin.hashed_password), "Admin password verify failed!"
        assert verify_password("expert123", expert.hashed_password), "Expert password verify failed!"
        print("Password verification passed.")

        await engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, ".")
    asyncio.run(reseed())
