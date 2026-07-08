export default function StatusBadge({ status }) {
  return <span className={`status-tag status-${status}`}>{status}</span>;
}
