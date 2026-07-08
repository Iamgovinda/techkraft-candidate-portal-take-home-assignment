export default function ScoreDots({ value }) {
  return (
    <span className="score-dots" aria-label={`Score ${value} of 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className={`score-dot ${n <= value ? "filled" : ""}`} />
      ))}
    </span>
  );
}
