"""Seed script: create default admin and expert users in the database."""
import asyncio
import sys

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.models.user import User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker


async def seed() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    Session: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False
    )

    async with Session() as session:
        # Check if users already exist
        result = await session.execute(select(User))
        existing = result.scalars().all()
        if existing:
            print(f"Users already exist ({len(existing)} found). Skipping seed.")
            return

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
        regular_user = User(
            username="user",
            email="user@petrocv.local",
            hashed_password=get_password_hash("user123"),
            role="user",
            is_active=True,
        )

        session.add(admin)
        session.add(expert)
        session.add(regular_user)
        await session.commit()

        await session.refresh(admin)
        await session.refresh(expert)

        print(f"Created admin (id={admin.id}) and expert (id={expert.id})")

        await engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, ".")
    asyncio.run(seed())
