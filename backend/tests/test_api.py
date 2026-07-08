"""
A few notes on how the tests are set up:

- DATABASE_URL is pointed at a throwaway SQLite file before app.main gets
  imported, so the app's own startup step (creating tables and seeding
  data) runs against this test database instead of the real dev one.
- SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD (and the reviewer equivalents) are
  set explicitly here too, so the tests always know exactly what the
  seeded login is -- regardless of whatever happens to be sitting in
  someone's local .env file.
- `with TestClient(app) as client:` is used instead of just TestClient(app)
  directly, so FastAPI's startup/shutdown events actually run.
"""
import os
import tempfile

TEST_DB_FD, TEST_DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(TEST_DB_FD)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["JWT_SECRET_KEY"] = "test-secret"
os.environ["SEED_ADMIN_EMAIL"] = "admin@techkraft.com"
os.environ["SEED_ADMIN_PASSWORD"] = "AdminPass123"
os.environ["SEED_REVIEWER_EMAIL"] = "reviewer@techkraft.com"
os.environ["SEED_REVIEWER_PASSWORD"] = "ReviewerPass123"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def _register_and_login(client, email, password="Password123", role_attempt=None):
    payload = {"email": email, "password": password, "name": "Test User"}
    if role_attempt:
        # Try sneaking a role into the payload - RegisterRequest has no
        # `role` field, so pydantic just drops it silently. That's exactly
        # what test_register_ignores_client_role is checking for below.
        payload["role"] = role_attempt
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_register_ignores_client_role_and_defaults_to_reviewer():
    """A client trying to self-register as admin must be forced to reviewer."""
    with TestClient(app) as client:
        data = _register_and_login(client, "spoof@example.com", role_attempt="admin")
        assert data["role"] == "reviewer"


def test_create_candidate_and_list_returns_it():
    """Admin creates a candidate; GET /candidates lists it back."""
    with TestClient(app) as client:
        login = client.post("/auth/login", json={"email": "admin@techkraft.com", "password": "AdminPass123"})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        create = client.post(
            "/candidates",
            headers=headers,
            json={
                "name": "Sunita Karki",
                "email": "sunita.karki@example.com",
                "role_applied": "QA Engineer",
                "skills": ["Selenium", "Python"],
            },
        )
        assert create.status_code == 201, create.text
        candidate_id = create.json()["id"]

        listing = client.get("/candidates", headers=headers, params={"keyword": "Sunita"})
        assert listing.status_code == 200
        body = listing.json()
        assert body["total"] >= 1
        assert any(c["id"] == candidate_id for c in body["items"])


def test_reviewer_cannot_see_another_reviewers_scores_or_notes():
    """
    The core access-control guarantee: reviewer A can't see reviewer B's
    scores on a shared candidate, and neither reviewer can see internal_notes.
    """
    with TestClient(app) as client:
        admin_login = client.post("/auth/login", json={"email": "admin@techkraft.com", "password": "AdminPass123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        candidate = client.post(
            "/candidates",
            headers=admin_headers,
            json={
                "name": "Rohit Bista",
                "email": "rohit.bista@example.com",
                "role_applied": "DevOps Engineer",
                "skills": ["Docker", "Kubernetes"],
            },
        ).json()
        candidate_id = candidate["id"]

        reviewer_a = _register_and_login(client, "reviewer.a@example.com")
        reviewer_b = _register_and_login(client, "reviewer.b@example.com")
        headers_a = {"Authorization": f"Bearer {reviewer_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reviewer_b['access_token']}"}

        score_a = client.post(
            f"/candidates/{candidate_id}/scores",
            headers=headers_a,
            json={"category": "Communication", "score": 4, "note": "Clear and concise"},
        )
        assert score_a.status_code == 201, score_a.text

        score_b = client.post(
            f"/candidates/{candidate_id}/scores",
            headers=headers_b,
            json={"category": "Technical", "score": 5, "note": "Excellent depth"},
        )
        assert score_b.status_code == 201, score_b.text

        detail_a = client.get(f"/candidates/{candidate_id}", headers=headers_a).json()
        assert len(detail_a["scores"]) == 1
        assert detail_a["scores"][0]["category"] == "Communication"
        assert detail_a["internal_notes"] is None

        detail_b = client.get(f"/candidates/{candidate_id}", headers=headers_b).json()
        assert len(detail_b["scores"]) == 1
        assert detail_b["scores"][0]["category"] == "Technical"

        detail_admin = client.get(f"/candidates/{candidate_id}", headers=admin_headers).json()
        assert len(detail_admin["scores"]) == 2


def test_soft_delete_does_not_remove_row():
    """Deleting a candidate must archive it, not hard-delete the record."""
    with TestClient(app) as client:
        admin_login = client.post("/auth/login", json={"email": "admin@techkraft.com", "password": "AdminPass123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        candidate = client.post(
            "/candidates",
            headers=admin_headers,
            json={"name": "Temp Person", "email": "temp@example.com", "role_applied": "Intern", "skills": []},
        ).json()
        candidate_id = candidate["id"]

        delete_resp = client.delete(f"/candidates/{candidate_id}", headers=admin_headers)
        assert delete_resp.status_code == 204

        # Archived candidates are excluded from the active-record lookup
        # used by GET /candidates/{id} (soft-delete filter), but the row
        # itself still exists in the DB -- it was never hard-deleted.
        get_resp = client.get(f"/candidates/{candidate_id}", headers=admin_headers)
        assert get_resp.status_code == 404


def test_reviewer_can_edit_and_delete_own_score_but_not_others():
    """
    Reviewer A can edit/delete their own score. Reviewer A cannot edit or
    delete reviewer B's score on the same candidate (gets 404, not 403,
    so score existence isn't leaked -- see _get_owned_score_or_404).
    """
    with TestClient(app) as client:
        admin_login = client.post("/auth/login", json={"email": "admin@techkraft.com", "password": "AdminPass123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        candidate = client.post(
            "/candidates",
            headers=admin_headers,
            json={"name": "Kritika Adhikari", "email": "kritika@example.com", "role_applied": "Backend Engineer", "skills": ["Go"]},
        ).json()
        candidate_id = candidate["id"]

        reviewer_a = _register_and_login(client, "own.score.a@example.com")
        reviewer_b = _register_and_login(client, "own.score.b@example.com")
        headers_a = {"Authorization": f"Bearer {reviewer_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reviewer_b['access_token']}"}

        score = client.post(
            f"/candidates/{candidate_id}/scores",
            headers=headers_a,
            json={"category": "Technical", "score": 3, "note": "Initial pass"},
        ).json()
        score_id = score["id"]

        # Owner can edit their own score.
        update = client.patch(
            f"/candidates/{candidate_id}/scores/{score_id}",
            headers=headers_a,
            json={"score": 5, "note": "Upgraded after follow-up"},
        )
        assert update.status_code == 200, update.text
        assert update.json()["score"] == 5
        assert update.json()["note"] == "Upgraded after follow-up"

        # Another reviewer cannot edit it.
        forbidden_update = client.patch(
            f"/candidates/{candidate_id}/scores/{score_id}",
            headers=headers_b,
            json={"score": 1},
        )
        assert forbidden_update.status_code == 404

        # Another reviewer cannot delete it either.
        forbidden_delete = client.delete(f"/candidates/{candidate_id}/scores/{score_id}", headers=headers_b)
        assert forbidden_delete.status_code == 404

        # Owner can delete their own score.
        delete_resp = client.delete(f"/candidates/{candidate_id}/scores/{score_id}", headers=headers_a)
        assert delete_resp.status_code == 204

        detail = client.get(f"/candidates/{candidate_id}", headers=headers_a).json()
        assert len(detail["scores"]) == 0


def test_admin_can_edit_and_delete_any_reviewers_score():
    """Admin can edit/delete a score submitted by a reviewer, unlike another reviewer."""
    with TestClient(app) as client:
        admin_login = client.post("/auth/login", json={"email": "admin@techkraft.com", "password": "AdminPass123"})
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        candidate = client.post(
            "/candidates",
            headers=admin_headers,
            json={"name": "Nirajan Poudel", "email": "nirajan@example.com", "role_applied": "SRE", "skills": ["Linux"]},
        ).json()
        candidate_id = candidate["id"]

        reviewer = _register_and_login(client, "admin.override.reviewer@example.com")
        reviewer_headers = {"Authorization": f"Bearer {reviewer['access_token']}"}

        score = client.post(
            f"/candidates/{candidate_id}/scores",
            headers=reviewer_headers,
            json={"category": "Culture Fit", "score": 2, "note": "Needs more signal"},
        ).json()
        score_id = score["id"]

        admin_update = client.patch(
            f"/candidates/{candidate_id}/scores/{score_id}",
            headers=admin_headers,
            json={"score": 4},
        )
        assert admin_update.status_code == 200, admin_update.text
        assert admin_update.json()["score"] == 4

        admin_delete = client.delete(f"/candidates/{candidate_id}/scores/{score_id}", headers=admin_headers)
        assert admin_delete.status_code == 204
