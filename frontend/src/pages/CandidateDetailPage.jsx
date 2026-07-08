import { useEffect, useState, useCallback, useRef } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getCandidate, submitScore, updateScore, deleteScore, triggerSummary, deleteCandidate, updateInternalNotes, streamUrl } from "../api/candidates";
import StatusBadge from "../components/StatusBadge";
import ScoreRow from "../components/ScoreRow";
import ScoreForm from "../components/ScoreForm";
import { useAuth } from "../context/AuthContext";

export default function CandidateDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isAdmin, auth } = useAuth();

  const [candidate, setCandidate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [scoreSubmitting, setScoreSubmitting] = useState(false);
  const [summaryTriggering, setSummaryTriggering] = useState(false);
  const [notesDraft, setNotesDraft] = useState("");
  const [notesSaving, setNotesSaving] = useState(false);
  const [notesSaved, setNotesSaved] = useState(false);
  const [liveConnected, setLiveConnected] = useState(false);
  const pollRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const data = await getCandidate(id);
      setCandidate(data);
      setNotesDraft(data.internal_notes || "");
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load candidate");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  // Poll while a summary is generating, since the trigger endpoint returns
  // immediately and the real result lands via a background task.
  useEffect(() => {
    if (candidate?.ai_summary_status === "generating") {
      pollRef.current = setInterval(load, 1500);
      return () => clearInterval(pollRef.current);
    }
    return undefined;
  }, [candidate?.ai_summary_status, load]);

  // Live score updates over SSE. A browser's EventSource can't set an
  // Authorization header, so the token is passed as a query param instead
  // and checked by get_current_user_sse on the backend (see app/auth.py).
  useEffect(() => {
    const token = localStorage.getItem("tk_token");
    if (!token) return undefined;

    const es = new EventSource(`${streamUrl(id)}?token=${encodeURIComponent(token)}`);
    es.addEventListener("connected", () => setLiveConnected(true));
    es.addEventListener("score_created", () => load());
    es.addEventListener("score_updated", () => load());
    es.addEventListener("score_deleted", () => load());
    es.onerror = () => setLiveConnected(false);
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  async function handleScoreSubmit(payload) {
    setScoreSubmitting(true);
    try {
      await submitScore(id, payload);
      await load();
    } finally {
      setScoreSubmitting(false);
    }
  }

  async function handleUpdateScore(scoreId, payload) {
    await updateScore(id, scoreId, payload);
    await load();
  }

  async function handleDeleteScore(scoreId) {
    await deleteScore(id, scoreId);
    await load();
  }

  async function handleTriggerSummary() {
    setSummaryTriggering(true);
    try {
      const res = await triggerSummary(id);
      setCandidate((c) => ({ ...c, ai_summary_status: res.ai_summary_status, ai_summary: null }));
    } catch (err) {
      setError(err.message || "Failed to trigger summary");
    } finally {
      setSummaryTriggering(false);
    }
  }

  async function handleSaveNotes() {
    setNotesSaving(true);
    setNotesSaved(false);
    try {
      await updateInternalNotes(id, notesDraft);
      setNotesSaved(true);
    } catch (err) {
      setError(err.message || "Failed to save notes");
    } finally {
      setNotesSaving(false);
    }
  }

  async function handleDelete() {
    if (!confirm("Archive this candidate? This is a soft delete — the record is kept, just marked archived.")) return;
    await deleteCandidate(id);
    navigate("/");
  }

  if (loading) return <div className="page"><div className="empty-state">Loading candidate…</div></div>;
  if (error && !candidate) return <div className="page"><div className="form-error">{error}</div></div>;
  if (!candidate) return null;

  return (
    <div className="page">
      <span className="back-link" onClick={() => navigate("/")}>← Back to candidates</span>

      <div className="page-header">
        <div>
          <h1 className="page-title">{candidate.name}</h1>
          <p className="page-subtitle">
            <span className={`live-dot ${liveConnected ? "on" : ""}`} />
            {liveConnected ? "Live updates connected" : "Live updates offline"}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <StatusBadge status={candidate.status} />
          {isAdmin && (
            <button className="btn btn-sm btn-danger" onClick={handleDelete}>Archive</button>
          )}
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className="detail-grid">
        <div>
          <div className="card detail-section">
            <h3>Profile</h3>
            <div className="profile-row"><span className="label">Email</span><span className="value">{candidate.email}</span></div>
            <div className="profile-row"><span className="label">Role applied</span><span className="value">{candidate.role_applied}</span></div>
            <div className="profile-row"><span className="label">Applied on</span><span className="value">{new Date(candidate.created_at).toLocaleDateString()}</span></div>
            <div className="profile-row">
              <span className="label">Skills</span>
              <span className="value">{candidate.skills.map((s) => <span key={s} className="skill-chip">{s}</span>)}</span>
            </div>
          </div>

          <div className="card detail-section">
            <h3>Scores {!isAdmin && "(yours only)"}</h3>
            {candidate.scores.length === 0 ? (
              <p className="summary-placeholder">No scores submitted yet.</p>
            ) : (
              candidate.scores.map((s) => (
                <ScoreRow
                  key={s.id}
                  score={s}
                  canManage={isAdmin || s.reviewer_id === auth?.userId}
                  onUpdate={handleUpdateScore}
                  onDelete={handleDeleteScore}
                />
              ))
            )}
            <div style={{ marginTop: 16 }}>
              <ScoreForm onSubmit={handleScoreSubmit} submitting={scoreSubmitting} />
            </div>
          </div>
        </div>

        <div>
          <div className="card detail-section">
            <h3>AI summary</h3>
            <div className="summary-box">
              {candidate.ai_summary_status === "generating" ? (
                <span className="summary-placeholder loading-dots">Generating summary</span>
              ) : candidate.ai_summary_status === "failed" ? (
                <span style={{ color: "var(--danger)" }}>Summary generation failed. Try again.</span>
              ) : candidate.ai_summary ? (
                candidate.ai_summary
              ) : (
                <span className="summary-placeholder">No summary generated yet.</span>
              )}
            </div>
            <button
              className="btn"
              style={{ marginTop: 12 }}
              onClick={handleTriggerSummary}
              disabled={summaryTriggering || candidate.ai_summary_status === "generating"}
            >
              {candidate.ai_summary_status === "generating" ? "Generating…" : "Generate AI summary"}
            </button>
          </div>

          {isAdmin && (
            <div className="card detail-section">
              <h3>Internal notes <span className="admin-tag">admin only</span></h3>
              <div className="notes-box">
                <textarea
                  value={notesDraft}
                  onChange={(e) => { setNotesDraft(e.target.value); setNotesSaved(false); }}
                  placeholder="Notes visible to admins only…"
                />
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 10 }}>
                <button className="btn btn-sm" onClick={handleSaveNotes} disabled={notesSaving}>
                  {notesSaving ? "Saving…" : "Save notes"}
                </button>
                {notesSaved && <span className="score-meta">Saved</span>}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
