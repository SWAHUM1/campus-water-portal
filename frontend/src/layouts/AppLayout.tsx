import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { Brand } from "../components/Brand";
import { useAuth } from "../hooks/useAuth";
import { initials, roleLabel } from "../utils/format";
import { NAV_ITEMS, visibleNavItems } from "../utils/navigation";

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  if (!user) {
    return null;
  }

  const items = visibleNavItems(user.role);
  const current =
    items.find((item) =>
      item.end
        ? location.pathname === item.to
        : location.pathname.startsWith(item.to),
    ) ?? NAV_ITEMS[0];

  const handleLogout = async () => {
    setLoggingOut(true);
    await logout();
    setLoggingOut(false);
    navigate("/login", { replace: true });
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <aside className="sidebar" id="app-sidebar" data-open={menuOpen}>
        <Brand />
        <nav className="sidebar-nav" aria-label="Main navigation">
          <span className="nav-section-label">Workspace</span>
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                isActive ? "nav-link active" : "nav-link"
              }
              onClick={() => setMenuOpen(false)}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <strong>Campus Water Portal</strong>
          Human-reviewed water asset health
        </div>
      </aside>

      {menuOpen ? (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close navigation"
          onClick={() => setMenuOpen(false)}
        />
      ) : null}

      <div className="main-shell">
        <header className="topbar">
          <div className="topbar-context">
            <span className="topbar-eyebrow">Workspace</span>
            <p className="topbar-title">{current.label}</p>
          </div>
          <div className="topbar-actions">
            <button
              className="button button-secondary mobile-menu-button"
              type="button"
              onClick={() => setMenuOpen(true)}
              aria-label="Open navigation"
              aria-expanded={menuOpen}
              aria-controls="app-sidebar"
            >
              Menu
            </button>
            <div className="user-chip">
              <span className="user-avatar" aria-hidden="true">
                {initials(user.username)}
              </span>
              <span className="user-meta">
                <strong>{user.username}</strong>
                <span>{roleLabel(user.role)}</span>
              </span>
            </div>
            <button
              className="button button-ghost button-small"
              type="button"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              {loggingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </header>
        <main className="page" id="main-content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
