import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import { useState, useEffect } from "react";

export default function TopBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const isListPage = location.pathname === "/";

  const [query, setQuery] = useState(searchParams.get("keyword") || "");

  useEffect(() => {
    setQuery(searchParams.get("keyword") || "");
  }, [searchParams]);

  function handleSubmit(e) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (query.trim()) params.set("keyword", query.trim());
    navigate(`/?${params.toString()}`);
  }

  const title = isListPage ? "Candidates" : "Candidate Profile";

  return (
    <header className="topbar-admin">
      <span className="topbar-title">{title}</span>
      {isListPage && (
        <form className="topbar-search" onSubmit={handleSubmit}>
          <Search size={15} />
          <input
            placeholder="Search candidates by name or email…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </form>
      )}
    </header>
  );
}
