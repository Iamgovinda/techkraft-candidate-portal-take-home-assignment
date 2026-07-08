export default function StatCard({ label, value, color, loading }) {
  return (
    <div className="card stat-card">
      <span className="stat-label">
        <span className="stat-dot" style={{ background: color }} />
        {label}
      </span>
      <span className="stat-value">{loading ? "…" : value}</span>
    </div>
  );
}
