import json
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine, SessionLocal
from app.models import User, Candidate, RoleEnum, StatusEnum
from app.auth import hash_password
from app.routers import auth, candidates

app = FastAPI(title="TechKraft Candidate Review API", version="1.0.0")

# Which frontend URLs are allowed to call this API from the browser.
# Comes from the .env file so we don't have to hardcode it for every environment.
allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(candidates.router)


@app.on_event("startup")
def on_startup():
    os.makedirs("./data", exist_ok=True)
    Base.metadata.create_all(bind=engine)
    create_starter_accounts_and_candidates()


def create_starter_accounts_and_candidates():
    """
    Sets up one admin login, one reviewer login, and a few sample
    candidates the first time the app runs, so there's something to
    look at right after `docker compose up` instead of an empty screen.

    The admin login is only ever created here. There's no public
    endpoint that lets someone register as admin - anyone who signs up
    through the normal /auth/register form always becomes a reviewer.
    If you need another admin later, add them straight to the database
    or extend this function.

    Login details come from the .env file (SEED_ADMIN_EMAIL,
    SEED_ADMIN_PASSWORD, SEED_REVIEWER_EMAIL, SEED_REVIEWER_PASSWORD)
    so real credentials never sit directly in the code.
    """
    db = SessionLocal()
    try:
        admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@techkraft.com")
        admin_password = os.getenv("SEED_ADMIN_PASSWORD", "AdminPass123")
        admin_name = os.getenv("SEED_ADMIN_NAME", "Admin User")

        reviewer_email = os.getenv("SEED_REVIEWER_EMAIL", "reviewer@techkraft.com")
        reviewer_password = os.getenv("SEED_REVIEWER_PASSWORD", "ReviewerPass123")
        reviewer_name = os.getenv("SEED_REVIEWER_NAME", "Sample Reviewer")

        # Already set up on a previous run, nothing more to do.
        if db.query(User).filter(User.email == admin_email).first():
            return

        admin = User(
            email=admin_email,
            name=admin_name,
            hashed_password=hash_password(admin_password),
            role=RoleEnum.admin,
        )
        reviewer = User(
            email=reviewer_email,
            name=reviewer_name,
            hashed_password=hash_password(reviewer_password),
            role=RoleEnum.reviewer,
        )
        db.add_all([admin, reviewer])
        db.commit()

        sample_candidates = [
            Candidate(
                name="Aarav Shrestha",
                email="aarav.shrestha@example.com",
                role_applied="Backend Engineer",
                status=StatusEnum.new,
                skills=json.dumps(["Python", "FastAPI", "PostgreSQL"]),
                internal_notes="Referred by internal team member.",
            ),
            Candidate(
                name="Priya Gurung",
                email="priya.gurung@example.com",
                role_applied="Frontend Engineer",
                status=StatusEnum.reviewed,
                skills=json.dumps(["React", "TypeScript", "CSS"]),
                internal_notes="Strong portfolio, salary expectation on the higher end.",
            ),
            Candidate(
                name="Bibek Thapa",
                email="bibek.thapa@example.com",
                role_applied="Full Stack Engineer",
                status=StatusEnum.new,
                skills=json.dumps(["Node.js", "React", "AWS"]),
                internal_notes=None,
            ),
        ]
        db.add_all(sample_candidates)
        db.commit()
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}
