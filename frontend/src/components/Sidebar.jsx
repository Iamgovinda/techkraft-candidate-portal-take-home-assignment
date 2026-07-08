import { useNavigate, useLocation } from "react-router-dom";
import { Users, ShieldCheck, LogOut, LayoutGrid } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function Sidebar() {
  const { auth, isAdmin, signOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (!auth) return null;

  const onCandidates = location.pathname === "/" || location.pathname.startsWith("/candidates");

  return (
    <aside className="sidebar">
      <div className="sidebar-brand" onClick={() => navigate("/")}>
        <div className="sidebar-logo"><LayoutGrid size={18} /></div>
        <div>
          <div className="brand-mark">Tech<span className="accent-dot">Kraft</span></div>
          <div className="brand-sub">admin console</div>
        </div>
      </div>

      <nav className="sidebar-nav">
        <div className="sidebar-nav-label">Main</div>
        <button
          className={`sidebar-link ${onCandidates ? "active" : ""}`}
          onClick={() => navigate("/")}
        >
          <Users size={16} />
          <span>Candidates</span>
        </button>
      </nav>

      <div className="sidebar-footer">
        <div className="sidebar-user">
          <div className="sidebar-avatar">{auth.email?.[0]?.toUpperCase() || "?"}</div>
          <div className="sidebar-user-info">
            <div className="sidebar-user-email">{auth.email}</div>
            <div className="role-pill">
              {isAdmin && <ShieldCheck size={11} style={{ marginRight: 4, verticalAlign: -1 }} />}
              {auth.role}
            </div>
          </div>
        </div>
        <button className="btn btn-sm sidebar-signout" onClick={() => { signOut(); navigate("/login"); }}>
          <LogOut size={14} style={{ marginRight: 6, verticalAlign: -2 }} />
          Sign out
        </button>
      </div>
    </aside>
  );
}
