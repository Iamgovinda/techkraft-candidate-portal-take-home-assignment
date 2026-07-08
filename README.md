# TechKraft Candidate Review Dashboard

An internal tool for TechKraft's recruitment team. Reviewers score candidates
across a few categories, admins get full visibility (every score, plus
internal notes reviewers can't see), and anyone can kick off a mock AI-written
candidate summary.

Stack: **FastAPI + SQLAlchemy + SQLite** on the backend, **React + Vite** on
the frontend, and **Docker Compose** to run both together with one command.

---

## 1. Setup and run instructions

### Option A — Docker Compose (easiest)

```bash
cp .env.example .env    # then open .env and fill in your own values
docker compose up --build
```

- Backend: http://localhost:8000 (interactive docs at http://localhost:8000/docs)
- Frontend: http://localhost:5173

The first time the backend starts, it creates one admin account, one
reviewer account, and three sample candidates, so there's something to look
at right away instead of an empty screen.

The login details for those two accounts live in your `.env` file, under
`SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` and `SEED_REVIEWER_EMAIL` /
`SEED_REVIEWER_PASSWORD`. Nothing is hardcoded in the source — set whatever
you like in `.env` and that's what gets created. The frontend has a matching
`VITE_SEED_ADMIN_*` / `VITE_SEED_REVIEWER_*` pair in `frontend/.env` (just
for showing the demo login on the sign-in screen — make sure they match
what you put in the backend's `.env`).

New accounts created through the Register form on the site are **always**
created as `reviewer` — there's no way to ask for `admin` from the client
side (more on why in the ADR section below).

Note: the seed step only runs once, the very first time the database is
created — it checks whether the seed admin account already exists and
skips itself if so. So if you change the passwords in `.env` after the app
has already started once, that alone won't update anything. To force a
clean reseed:

```bash
docker compose down -v   # -v also removes the backend_data volume, i.e. the database
docker compose up --build
```

### Option B — running it without Docker

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend (separate terminal)
cd frontend
cp .env.example .env    # then fill in your own values
npm install
npm run dev
```

To reset the database here, just delete the file and restart:

```bash
rm backend/data/techkraft.db
```

### Running the tests

```bash
cd backend
pip install -r requirements.txt
pytest -v
```

The tests cover: creating and listing/filtering candidates, registration
always forcing the `reviewer` role, one reviewer not being able to see
another reviewer's scores or notes, soft-delete behaving correctly, and
score editing/deleting respecting ownership (a reviewer can only touch
their own score, an admin can touch any of them).

---

## 2. Architecture Decision Records

### ADR 1 — FastAPI over other options (Django, Express, Flask)

- **Context:** The backend needed to handle normal, fast CRUD work
  (candidates, scores) plus one slower, delayed operation (the mock AI
  summary) without pulling in something heavy like Celery just for a small
  app like this.
- **Decision:** FastAPI, using its built-in `BackgroundTasks` for the
  delayed summary work, and a plain `async def` route for the live
  score-updates stream.
- **Trade-off:** `BackgroundTasks` runs inside the same process and would
  be lost if the server restarted mid-summary — totally fine for a
  2-second mock call, but a bigger production app would want a real task
  queue (Celery or RQ with Redis) so that work survives a restart.
  Sticking with FastAPI's own tools keeps the whole thing to two
  containers instead of four.

### ADR 2 — SQLite with a proper service layer, instead of a NoSQL-style store

- **Context:** Candidates and scores are a small, clearly relational
  dataset — one candidate has many scores, and each score belongs to one
  reviewer. That maps naturally onto normal SQL joins and foreign keys, so
  a single-table NoSQL design would add complexity this app doesn't need
  at this size.
- **Decision:** SQLite (through SQLAlchemy), with indexes on the columns
  that actually get filtered on: `candidates.status`,
  `candidates.role_applied`, a combined `(status, role_applied)` index,
  and `scores.candidate_id`.
- **Trade-off:** SQLite doesn't handle a lot of concurrent writers the
  way Postgres would, and `skills` is stored as a JSON string in a text
  column with a simple text-match filter, rather than a proper indexed
  list type. That's fine for a small, single-file setup, but the first
  thing to change for a bigger, multi-reviewer deployment would be
  Postgres with a real `skills` table.

### ADR 3 — Access control checked on the server, never trusted from the client

- **Context:** Two rules had to hold no matter what the frontend sent:
  registration can never hand out an admin role, and one reviewer should
  never see another reviewer's scores or notes.
- **Decision:** `RegisterRequest` (the model behind `POST /auth/register`)
  simply has **no `role` field at all** — there's nothing for anyone to
  set, even by mistake. The role in the login token only ever comes from
  what's already saved in the database. Every read of a candidate
  (`GET /candidates/{id}`) filters scores down to the current reviewer's
  own `reviewer_id` unless they're an admin, and strips out
  `internal_notes` entirely for non-admins before the response is even
  built — not just hidden by the UI. The same ownership check applies to
  editing and deleting scores: reviewers can only touch their own, admins
  can touch any of them. If a reviewer tries poking at someone else's
  score, they get a 404 instead of a 403, so the response doesn't even
  confirm that score exists.
- **Trade-off:** admin accounts can only be created by the startup seed
  step (`app/main.py`) or by editing the database directly — there's no
  API route for it. That's on purpose, since it means there's no route
  left open for someone to escalate their own privileges. A real product
  would eventually want an admin-invite flow or an internal provisioning
  tool instead of relying on a seed step.

---

## 3. Debugging: bug identification

An earlier version of the candidate-search logic looked roughly like this:

```python
def search_candidates(status: str, keyword: str, page: int, page_size: int):
    all_candidates = db.execute("SELECT * FROM candidates").fetchall()
    filtered = [c for c in all_candidates if c["status"] == status]
    # ... also filter by keyword in Python ...
    offset = (page - 1) * page_size
    return filtered[offset : offset + page_size]
```

**The bug:** it pulls the *entire* candidates table into memory on every
single request, then filters and paginates it in Python instead of letting
the database do that work.

**Why that gets bad as the table grows:**
- Memory use and response time grow right along with the table size. With
  50 rows you'd never notice. With 500,000 rows, every list request loads
  the whole table into memory before doing anything useful with it.
- Any index on `status`, `role_applied`, or a keyword column goes to
  waste. Indexes exist so the database can skip rows it doesn't need —
  but `SELECT *` with no `WHERE` forces a full table scan every time
  anyway.
- The "pagination" isn't really saving anything. Slicing a Python list you
  already loaded in full costs the same whether you're looking at page 1
  or page 4,000.
- It gets worse under load, too — every concurrent request repeats the
  same full table scan, multiplying database and network load for no
  reason.

**The fix** (in `backend/app/services/candidate_service.py::list_candidates`)
pushes every filter into the SQL `WHERE` clause and lets `LIMIT`/`OFFSET`
handle pagination at the database level, so only the current page's rows
ever make it into Python:

```python
query = db.query(Candidate).filter(Candidate.deleted_at.is_(None))
if status_filter:
    query = query.filter(Candidate.status == status_filter)
if keyword:
    query = query.filter(or_(Candidate.name.ilike(f"%{keyword}%"),
                              Candidate.email.ilike(f"%{keyword}%")))
total = query.count()
items = query.order_by(Candidate.created_at.desc()) \
             .offset((page - 1) * page_size).limit(page_size).all()
```

This lets the database actually use its `status`/`role_applied` indexes,
keeps the result set small no matter how big the table gets, and keeps
`total` accurate through a real `COUNT(*)` on the filtered query instead of
`len()` on a list that's already fully loaded into memory.

A second, smaller bug turned up later during testing: `os.getenv()` only
ever reads *real* process environment variables — it doesn't read a `.env`
file by itself. That's a non-issue under Docker Compose, since Compose
reads `.env` and injects real environment variables into the container for
you. But running the backend directly (`uvicorn app.main:app --reload`)
skipped that step entirely, so every `SEED_*` and `JWT_SECRET_KEY` value
silently fell back to its hardcoded default instead of picking up `.env`.
Fixed by loading `.env` explicitly with `python-dotenv` in
`app/database.py` (the first project module `main.py` imports), using
`override=False` so a real environment variable — like the ones Docker
Compose sets — always wins over the file.

---

## 4. Learning reflection

Getting the mock summary generation and the live-updates stream working
together took a bit of trial and error — a background task can't reuse the
database session that was created for the original request, since that
session is already closed by the time the background task actually runs,
so it needs its own session instead. With more time, I'd look at swapping
the in-memory pub/sub queue (`app/events.py`) for something like Redis
Streams, so the live-updates feature keeps working even if this is ever
deployed across more than one instance — right now it only works within a
single running container.

The `.env` loading bug above was also a good reminder that "it works in
Docker" and "it works" aren't the same claim — Docker Compose was quietly
covering for a gap that any other way of running the app would have hit
immediately.

---

## 5. Known limitations

- Internal notes can be edited through `PATCH /candidates/{id}/notes`
  (admin only) and there's a Save button for it in the UI, but there's no
  edit history — a fuller version would log who changed what and when.
- Keyword search on `skills` uses a simple text match on a JSON string
  column rather than a proper list/array type or a real search index (see
  ADR 2) — good enough at this data size, not the long-term answer.
- The live-updates stream (`app/events.py`) only works within a single
  running container, since it's just an in-memory queue. A deployment
  with more than one instance would need something like Redis pub/sub so
  an update published on one instance reaches someone connected to
  another.
- A browser's `EventSource` can't set an `Authorization` header, so the
  live-updates endpoint accepts the login token as a `?token=` query
  parameter instead (`get_current_user_sse` in `app/auth.py`). That's a
  reasonable trade-off here, but it does mean the token could end up in
  server access logs — a production version would use a short-lived,
  single-use stream token instead of reusing the main login token.
- There's no rate limiting or refresh-token rotation on the login
  endpoints.

---

## 6. Example API calls (curl)

```bash
# Register a new reviewer (role is never accepted from the client -- always "reviewer")
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"Sita Rai","email":"sita@example.com","password":"Password123"}'

# Log in (use the SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD from your .env)
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"<SEED_ADMIN_EMAIL from your .env>","password":"<SEED_ADMIN_PASSWORD from your .env>"}'
# -> { "access_token": "...", "role": "admin", "email": "..." }

TOKEN="<paste access_token here>"

# List candidates, with filters and pagination
curl "http://localhost:8000/candidates?status=new&role_applied=Backend&page=1&page_size=20" \
  -H "Authorization: Bearer $TOKEN"

# Candidate detail
curl http://localhost:8000/candidates/<candidate_id> \
  -H "Authorization: Bearer $TOKEN"

# Submit a score
curl -X POST http://localhost:8000/candidates/<candidate_id>/scores \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"category":"Technical","score":4,"note":"Solid fundamentals"}'

# Update a score (reviewers: only their own; admins: any score)
curl -X PATCH http://localhost:8000/candidates/<candidate_id>/scores/<score_id> \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"score":5,"note":"Upgraded after a follow-up call"}'

# Delete a score (reviewers: only their own; admins: any score)
curl -X DELETE http://localhost:8000/candidates/<candidate_id>/scores/<score_id> \
  -H "Authorization: Bearer $TOKEN"

# Kick off a mock AI summary (comes back right away with status=generating,
# poll GET /candidates/{id} and it flips to "completed" about 2s later)
curl -X POST http://localhost:8000/candidates/<candidate_id>/summary \
  -H "Authorization: Bearer $TOKEN"

# Admin only: edit internal notes
curl -X PATCH http://localhost:8000/candidates/<candidate_id>/notes \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"internal_notes":"Strong culture fit, fast-track to onsite."}'

# Archive a candidate (soft delete -- the record is kept, never actually removed)
curl -X DELETE http://localhost:8000/candidates/<candidate_id> \
  -H "Authorization: Bearer $TOKEN"

# Live stream of score updates as they happen
curl -N "http://localhost:8000/candidates/<candidate_id>/stream?token=$TOKEN"
```

---

## Directory structure

```
/
├── README.md
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── auth.py
│   │   ├── events.py
│   │   ├── routers/
│   │   │   ├── auth.py
│   │   │   └── candidates.py
│   │   └── services/
│   │       └── candidate_service.py
│   └── tests/
│       └── test_api.py
└── frontend/
    ├── Dockerfile
    ├── .env.example
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css
        ├── api/ (client.js, auth.js, candidates.js)
        ├── context/AuthContext.jsx
        ├── components/ (Sidebar, TopBar, StatusBadge, ScoreDots, ScoreForm, ScoreRow, StatCard, ProtectedRoute)
        └── pages/ (LoginPage, CandidateListPage, CandidateDetailPage)
```
