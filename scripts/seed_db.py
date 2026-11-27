"""Initialize database tables and seed 120 sample Indian companies."""

from __future__ import annotations

from data.sample.demo_dataset import seed_demo_database
from database.connection import init_db, session_scope


def main() -> None:
    init_db()
    with session_scope() as session:
        summary = seed_demo_database(session)
    print(f"Database ready: {summary}")


if __name__ == "__main__":
    main()
