"""Explicit user seeding (never auto-run at import or app startup).

Usage::

    RETAILOPS_SEED_PASSWORD=<secret> uv run python -m retailops.infrastructure.seed

Users come from ``fixtures/retail/users.json`` (no credentials in files);
passwords are hashed with PBKDF2 before storage. Idempotent upsert semantics.
"""

import os
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.orm import Session

from retailops.domain.fixtures import FixtureUser, load_fixtures
from retailops.infrastructure.app_models import UserRegionRow, UserRow
from retailops.infrastructure.security import hash_password


def seed_users(session: Session, users: Sequence[FixtureUser], password: str) -> int:
    stored_hash = hash_password(password)
    for fixture_user in users:
        user = session.get(UserRow, fixture_user.user_id)
        if user is None:
            user = UserRow(
                user_id=fixture_user.user_id,
                password_hash=stored_hash,
                role=fixture_user.role,
                active=True,
            )
            session.add(user)
        else:
            user.password_hash = stored_hash
            user.role = fixture_user.role
            user.active = True
        session.flush()
        session.query(UserRegionRow).filter_by(user_id=fixture_user.user_id).delete()
        session.add_all(
            UserRegionRow(user_id=fixture_user.user_id, region=region)
            for region in fixture_user.regions
        )
        session.flush()
    return len(users)


def main() -> int:
    password = os.getenv("RETAILOPS_SEED_PASSWORD")
    if not password:
        print("RETAILOPS_SEED_PASSWORD is required", file=sys.stderr)
        return 2

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from retailops.config import Settings

    settings = Settings()
    if settings.database_url is None:
        print("RETAILOPS_DATABASE_URL is not set", file=sys.stderr)
        return 2
    fixture_dir = Path(os.getenv("RETAILOPS_FIXTURE_DIR", "fixtures/retail"))
    users = load_fixtures(fixture_dir).users

    url = settings.database_url.get_secret_value().replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        count = seed_users(session, users, password)
        session.commit()
    print(f"seeded {count} users")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
