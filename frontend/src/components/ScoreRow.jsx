import { useState } from "react";
import ScoreDots from "./ScoreDots";

const CATEGORIES = ["Technical", "Communication", "Problem Solving", "Culture Fit", "System Design"];

export default function ScoreRow({ score, canManage, onUpdate, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [category, setCategory] = useState(score.category);
  const [value, setValue] = useState(score.score);
  const [note, setNote] = useState(score.note || "");
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  async function handleSave() {
    setSaving(true);
    setError("");
    try {
      await onUpdate(score.id, { category, score: Number(value), note: note.trim() || undefined });
      setEditing(false);
    } catch (err) {
      setError(err.message || "Failed to update score");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!confirm("Delete this score? This cannot be undone.")) return;
    setDeleting(true);
    setError("");
    try {
      await onDelete(score.id);
    } catch (err) {
      setError(err.message || "Failed to delete score");
      setDeleting(false);
    }
  }

  if (editing) {
    return (
      <div className="score-row" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
        {error && <div className="form-error" style={{ marginBottom: 0 }}>{error}</div>}
        <div className="score-form-row">
          <div className="field" style={{ marginBottom: 0, minWidth: 150 }}>
            <label>Category</label>
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="field" style={{ marginBottom: 0, minWidth: 80 }}>
            <label>Score</label>
            <select value={value} onChange={(e) => setValue(e.target.value)}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
          <div className="field" style={{ marginBottom: 0, flex: 1, minWidth: 160 }}>
            <label>Note</label>
            <input value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn btn-primary btn-sm" onClick={handleSave} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
          <button className="btn btn-sm" onClick={() => setEditing(false)} disabled={saving}>Cancel</button>
        </div>
      </div>
    );
  }

  return (
    <div className="score-row">
      <div>
        <div style={{ fontWeight: 500 }}>{score.category}</div>
        <div className="score-meta">
          Reviewed by {score.reviewer_name}
          {score.reviewer_role === "admin" && <span className="admin-tag" style={{ marginLeft: 6 }}>admin</span>}
        </div>
        {score.note && <div className="score-meta">{score.note}</div>}
        <div className="score-meta">{new Date(score.created_at).toLocaleString()}</div>
        {error && <div className="form-error" style={{ marginTop: 6, marginBottom: 0 }}>{error}</div>}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <ScoreDots value={score.score} />
        {canManage && (
          <div style={{ display: "flex", gap: 6 }}>
            <button className="btn btn-sm" onClick={() => setEditing(true)}>Edit</button>
            <button className="btn btn-sm btn-danger" onClick={handleDelete} disabled={deleting}>
              {deleting ? "…" : "Delete"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
