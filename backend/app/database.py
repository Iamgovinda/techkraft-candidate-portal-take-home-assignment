"""
Sets up the database connection.

Uses SQLite by default since it's just a file, needs nothing extra
installed, and is enough for this small internal tool to run with a
single `docker compose up`. The connection string comes from an
environment variable, so moving to Postgres (or anything else) later
is just a config change, not a code change.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# When running through Docker Compose, the real env vars are already set
# by the time this process starts, so this is a no-op there. When running
# the backend directly (e.g. `uvicorn app.main:app --reload`), nothing
# else reads the .env file for us, so we load it by hand here -- this
# runs before any other app module reads its own env vars, since
# app/database.py is always the first project module main.py imports.
# `override=False` means a real environment variable always wins over
# whatever is in .env, which matters for the Docker Compose case.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/techkraft.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a request-scoped DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
