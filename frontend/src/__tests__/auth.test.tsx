import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../context/AuthContext";
import { useAuth } from "../hooks/useAuth";
import {
  clearAccessToken,
  refreshSession,
  setAccessToken,
} from "../services/api";
import { loginRequest, logoutRequest } from "../services/auth";
import type { TokenResponse, User } from "../types/api";

vi.mock("../services/api", () => ({
  refreshSession: vi.fn(),
  clearAccessToken: vi.fn(),
  setAccessToken: vi.fn(),
}));

vi.mock("../services/auth", () => ({
  loginRequest: vi.fn(),
  logoutRequest: vi.fn(),
}));

const fieldUser: User = {
  id: 7,
  username: "field.worker",
  role: "field_user",
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  last_login_at: null,
};

const session: TokenResponse = {
  access_token: "access-token",
  token_type: "bearer",
  expires_in: 1800,
  user: fieldUser,
};

function Harness() {
  const { status, user, login, logout } = useAuth();
  return (
    <div>
      <span data-testid="status">{status}</span>
      <span data-testid="user">{user?.username ?? "none"}</span>
      <button type="button" onClick={() => void login("field.worker", "password123")}>
        Login
      </button>
      <button type="button" onClick={() => void logout()}>
        Logout
      </button>
    </div>
  );
}

describe("AuthProvider", () => {
  beforeEach(() => {
    vi.mocked(refreshSession).mockResolvedValue(null);
    vi.mocked(loginRequest).mockReset();
    vi.mocked(logoutRequest).mockReset();
    vi.mocked(setAccessToken).mockReset();
    vi.mocked(clearAccessToken).mockReset();
  });

  it("restores an authenticated session from the refresh cookie", async () => {
    vi.mocked(refreshSession).mockResolvedValue(session);

    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );

    expect(screen.getByTestId("status")).toHaveTextContent("loading");
    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("authenticated");
    });
    expect(screen.getByTestId("user")).toHaveTextContent("field.worker");
    expect(setAccessToken).toHaveBeenCalledWith("access-token");
  });

  it("starts anonymous when no refresh session is available", async () => {
    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("anonymous");
    });
    expect(screen.getByTestId("user")).toHaveTextContent("none");
  });

  it("logs in and exposes the current user", async () => {
    vi.mocked(loginRequest).mockResolvedValue(session);

    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("anonymous");
    });

    fireEvent.click(screen.getByRole("button", { name: "Login" }));

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("authenticated");
    });
    expect(screen.getByTestId("user")).toHaveTextContent("field.worker");
    expect(loginRequest).toHaveBeenCalledWith("field.worker", "password123");
  });

  it("clears local auth state on logout", async () => {
    vi.mocked(refreshSession).mockResolvedValue(session);
    vi.mocked(logoutRequest).mockResolvedValue();

    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("authenticated");
    });

    fireEvent.click(screen.getByRole("button", { name: "Logout" }));

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("anonymous");
    });
    expect(clearAccessToken).toHaveBeenCalled();
  });

  it("clears local auth state even if the server logout fails", async () => {
    vi.mocked(refreshSession).mockResolvedValue(session);
    vi.mocked(logoutRequest).mockRejectedValue(new Error("network down"));

    render(
      <AuthProvider>
        <Harness />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("authenticated");
    });

    fireEvent.click(screen.getByRole("button", { name: "Logout" }));

    await waitFor(() => {
      expect(screen.getByTestId("status")).toHaveTextContent("anonymous");
    });
    expect(clearAccessToken).toHaveBeenCalled();
  });
});
