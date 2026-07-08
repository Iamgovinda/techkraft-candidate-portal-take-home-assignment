import { useState } from "react";

const CATEGORIES = ["Technical", "Communication", "Problem Solving", "Culture Fit", "System Design"];

export default function ScoreForm({ onSubmit, submitting }) {
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [score, setScore] = useState(3);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      await onSubmit({ category, score: Number(score), note: note.trim() || undefined });
      setNote("");
    } catch (err) {
      setError(err.message || "Could not submit score");
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      {error && <div className="form-error">{error}</div>}
      <div className="score-form-row">
        <div className="field" style={{ marginBottom: 0, minWidth: 160 }}>
          <label>Category</label>
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0, minWidth: 90 }}>
          <label>Score (1–5)</label>
          <select value={score} onChange={(e) => setScore(e.target.value)}>
            {[1, 2, 3, 4, 5].map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ marginBottom: 0, flex: 1, minWidth: 200 }}>
          <label>Note (optional)</label>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add context for this score" />
        </div>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? "Submitting…" : "Submit score"}
        </button>
      </div>
    </form>
  );
}
