import { Outlet } from "react-router-dom";

import { Brand } from "../components/Brand";

export function AuthLayout() {
  return (
    <div className="auth-layout">
      <aside className="auth-aside">
        <Brand caption="Operations workspace" to="/login" />
        <div className="auth-aside-content">
          <h1>Keep every drain, pond, and channel on the map.</h1>
          <p>
            Report water asset conditions with geotagged photos, review the
            evidence, and route confirmed issues to the right maintenance team.
          </p>
          <ul className="auth-points">
            <li>Human-confirmed labels keep AI advisory, never automatic.</li>
            <li>Privacy blur runs before any photo is stored.</li>
            <li>Ticket timelines and audit records preserve accountability.</li>
          </ul>
        </div>
        <p style={{ position: "relative", zIndex: 1, margin: 0, fontSize: "0.78rem" }}>
          Campus Water AI · Software-only field workflow
        </p>
      </aside>
      <main className="auth-main">
        <Outlet />
      </main>
    </div>
  );
}
