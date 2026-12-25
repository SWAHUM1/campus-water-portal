import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
  type AuthStatus,
} from "../context/AuthContext";
import { GuestRoute } from "../routes/GuestRoute";
import { ProtectedRoute } from "../routes/ProtectedRoute";
import { RoleRoute } from "../routes/RoleRoute";
import type { Role, User } from "../types/api";

function user(role: Role): User {
  return {
    id: 1,
    username: `${role}.user`,
    role,
    is_active: true,
    created_at: "2026-01-01T00:00:00Z",
    last_login_at: null,
  };
}

function authValue(
  status: AuthStatus,
  role: Role | null = null,
): AuthContextValue {
  return {
    status,
    user: role ? user(role) : null,
    login: vi.fn(async () => undefined),
    logout: vi.fn(async () => undefined),
  };
}

function renderWithAuth(
  path: string,
  auth: AuthContextValue,
  routes: React.ReactNode,
) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={auth}>
        <Routes>{routes}</Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("route guards", () => {
  it("redirects anonymous users away from protected routes", () => {
    renderWithAuth(
      "/secret",
      authValue("anonymous"),
      <>
        <Route element={<ProtectedRoute />}>
          <Route path="/secret" element={<div>Secret page</div>} />
        </Route>
        <Route path="/login" element={<div>Login page</div>} />
      </>,
    );

    expect(screen.getByText("Login page")).toBeInTheDocument();
  });

  it("renders protected content for authenticated users", () => {
    renderWithAuth(
      "/secret",
      authValue("authenticated", "viewer"),
      <>
        <Route element={<ProtectedRoute />}>
          <Route path="/secret" element={<div>Secret page</div>} />
        </Route>
        <Route path="/login" element={<div>Login page</div>} />
      </>,
    );

    expect(screen.getByText("Secret page")).toBeInTheDocument();
  });

  it("shows a session loader while auth status is loading", () => {
    renderWithAuth(
      "/secret",
      authValue("loading"),
      <>
        <Route element={<ProtectedRoute />}>
          <Route path="/secret" element={<div>Secret page</div>} />
        </Route>
        <Route path="/login" element={<div>Login page</div>} />
      </>,
    );

    expect(screen.queryByText("Secret page")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Checking your session")).toBeInTheDocument();
  });

  it("redirects a field user away from admin-only routes", () => {
    renderWithAuth(
      "/admin",
      authValue("authenticated", "field_user"),
      <>
        <Route path="/" element={<div>Home page</div>} />
        <Route element={<RoleRoute roles={["admin"]} />}>
          <Route path="/admin" element={<div>Admin page</div>} />
        </Route>
      </>,
    );

    expect(screen.getByText("Home page")).toBeInTheDocument();
    expect(screen.queryByText("Admin page")).not.toBeInTheDocument();
  });

  it("allows an admin through an admin-only route", () => {
    renderWithAuth(
      "/admin",
      authValue("authenticated", "admin"),
      <>
        <Route path="/" element={<div>Home page</div>} />
        <Route element={<RoleRoute roles={["admin"]} />}>
          <Route path="/admin" element={<div>Admin page</div>} />
        </Route>
      </>,
    );

    expect(screen.getByText("Admin page")).toBeInTheDocument();
  });

  it("sends authenticated users from guest routes to the dashboard", () => {
    renderWithAuth(
      "/login",
      authValue("authenticated", "viewer"),
      <>
        <Route element={<GuestRoute />}>
          <Route path="/login" element={<div>Login page</div>} />
        </Route>
        <Route path="/" element={<div>Home page</div>} />
      </>,
    );

    expect(screen.getByText("Home page")).toBeInTheDocument();
  });
});
