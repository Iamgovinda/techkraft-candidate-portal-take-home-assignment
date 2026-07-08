import { useEffect, useState, useCallback } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { listCandidates, createCandidate, deleteCandidate } from "../api/candidates";
import StatusBadge from "../components/StatusBadge";
import StatCard from "../components/StatCard";
import { useAuth } from "../context/AuthContext";

const PAGE_SIZE = 20;
const STATUS_OPTIONS = ["", "new", "reviewed", "hired", "rejected"];
const STAT_DEFS = [
  { key: "", label: "Total", color: "var(--accent)" },
  { key: "new", label: "New", color: "var(--status-new)" },
  { key: "reviewed", label: "Reviewed", color: "var(--status-reviewed)" },
  { key: "hired", label: "Hired", color: "var(--status-hired)" },
  { key: "rejected", label: "Rejected", color: "var(--status-rejected)" },
];

export default function CandidateListPage() {
  const [searchParams] = useSearchParams();

  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [status, setStatus] = useState("");
  const [roleApplied, setRoleApplied] = useState("");
  const [skill, setSkill] = useState("");
  const [keyword, setKeyword] = useState(searchParams.get("keyword") || "");

  const [stats, setStats] = useState({});
  const [statsLoading, setStatsLoading] = useState(true);

  const [showAddForm, setShowAddForm] = useState(false);
  const [archivingId, setArchivingId] = useState(null);
  const { isAdmin } = useAuth();
  const navigate = useNavigate();

  // Picks up ?keyword= set by the top bar's search box, so a search
  // typed there re-runs the same filtered fetch as the in-page filter bar.
  useEffect(() => {
    const kw = searchParams.get("keyword") || "";
    setKeyword(kw);
    setPage(1);
  }, [searchParams]);

  const fetchCandidates = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await listCandidates({
        status: status || undefined,
        role_applied: roleApplied || undefined,
        skill: skill || undefined,
        keyword: keyword || undefined,
        page,
        page_size: PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err.message || "Failed to load candidates");
    } finally {
      setLoading(false);
    }
  }, [status, roleApplied, skill, keyword, page]);

  useEffect(() => { fetchCandidates(); }, [fetchCandidates]);

  const fetchStats = useCallback(async () => {
    setStatsLoading(true);
    try {
      const results = await Promise.all(
        STAT_DEFS.map((s) =>
          listCandidates({ status: s.key || undefined, page: 1, page_size: 1 })
        )
      );
      const next = {};
      STAT_DEFS.forEach((s, i) => { next[s.key] = results[i].total; });
      setStats(next);
    } catch {
      // Stat cards are a nice-to-have; a failure here shouldn't block the
      // main candidate table from rendering.
    } finally {
      setStatsLoading(false);
    }
  }, []);

  useEffect(() => { fetchStats(); }, [fetchStats]);

  function applyFilters(e) {
    e.preventDefault();
    setPage(1);
    fetchCandidates();
  }

  function refreshAll() {
    fetchCandidates();
    fetchStats();
  }

  async function handleArchive(e, candidateId) {
    e.stopPropagation(); // don't trigger the row click (which opens the detail page)
    if (!confirm("Archive this candidate? This is a soft delete — the record is kept, just marked archived.")) {
      return;
    }
    setArchivingId(candidateId);
    try {
      await deleteCandidate(candidateId);
      refreshAll();
    } catch (err) {
      setError(err.message || "Failed to archive candidate");
    } finally {
      setArchivingId(null);
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="page">
      <div className="stats-grid">
        {STAT_DEFS.map((s) => (
          <StatCard key={s.key || "total"} label={s.label} color={s.color} value={stats[s.key] ?? 0} loading={statsLoading} />
        ))}
      </div>

      <div className="page-header">
        <div>
          <h1 className="page-title">Candidate pipeline</h1>
          <p className="page-subtitle">{total} total · page {page} of {totalPages}</p>
        </div>
        {isAdmin && (
          <button className="btn btn-primary" onClick={() => setShowAddForm((s) => !s)}>
            <Plus size={15} style={{ verticalAlign: -2, marginRight: 4 }} />
            {showAddForm ? "Close" : "Add candidate"}
          </button>
        )}
      </div>

      {showAddForm && (
        <AddCandidateForm onCreated={() => { setShowAddForm(false); refreshAll(); }} />
      )}

      <form className="filter-bar" onSubmit={applyFilters}>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>{s ? s : "All statuses"}</option>
          ))}
        </select>
        <input placeholder="Role applied" value={roleApplied} onChange={(e) => setRoleApplied(e.target.value)} />
        <input placeholder="Skill" value={skill} onChange={(e) => setSkill(e.target.value)} />
        <input placeholder="Search name or email…" value={keyword} onChange={(e) => setKeyword(e.target.value)} />
        <button type="submit" className="btn">Apply filters</button>
      </form>

      {error && <div className="form-error">{error}</div>}

      <div className="card">
        {loading ? (
          <div className="empty-state">Loading candidates…</div>
        ) : items.length === 0 ? (
          <div className="empty-state">No candidates match these filters.</div>
        ) : (
          <table className="candidate-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Role applied</th>
                <th>Skills</th>
                <th>Status</th>
                {isAdmin && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {items.map((c) => (
                <tr key={c.id} className="candidate-row" onClick={() => navigate(`/candidates/${c.id}`)}>
                  <td>
                    <div className="candidate-name">{c.name}</div>
                    <div className="candidate-email">{c.email}</div>
                  </td>
                  <td>{c.role_applied}</td>
                  <td>
                    {c.skills.map((s) => <span key={s} className="skill-chip">{s}</span>)}
                  </td>
                  <td><StatusBadge status={c.status} /></td>
                  {isAdmin && (
                    <td>
                      <button
                        className="btn btn-sm btn-danger"
                        disabled={archivingId === c.id}
                        onClick={(e) => handleArchive(e, c.id)}
                      >
                        {archivingId === c.id ? "Archiving…" : "Archive"}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {totalPages > 1 && (
        <div className="pagination">
          <button className="btn btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>← Prev</button>
          <span>Page {page} of {totalPages}</span>
          <button className="btn btn-sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next →</button>
        </div>
      )}
    </div>
  );
}

function AddCandidateForm({ onCreated }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [roleApplied, setRoleApplied] = useState("");
  const [skills, setSkills] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await createCandidate({
        name,
        email,
        role_applied: roleApplied,
        skills: skills.split(",").map((s) => s.trim()).filter(Boolean),
      });
      onCreated();
    } catch (err) {
      setError(err.message || "Failed to create candidate");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="card" style={{ padding: 20, marginBottom: 18 }}>
      <h3 style={{ marginTop: 0 }}>New candidate</h3>
      {error && <div className="form-error">{error}</div>}
      <form onSubmit={handleSubmit}>
        <div className="score-form-row">
          <div className="field" style={{ marginBottom: 0 }}>
            <label>Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label>Email</label>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label>Role applied</label>
            <input value={roleApplied} onChange={(e) => setRoleApplied(e.target.value)} required />
          </div>
          <div className="field" style={{ marginBottom: 0, flex: 1 }}>
            <label>Skills (comma-separated)</label>
            <input value={skills} onChange={(e) => setSkills(e.target.value)} placeholder="Python, React" />
          </div>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Adding…" : "Add candidate"}
          </button>
        </div>
      </form>
    </div>
  );
}
