import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { AdminUsersPage } from "../pages/AdminUsersPage";
import { fetchUsers, updateUser } from "../services/resources";
import type { Page, User } from "../types/api";

vi.mock("../services/resources", () => ({
  fetchUsers: vi.fn(),
  updateUser: vi.fn(),
}));

const adminAuth: AuthContextValue = {
  status: "authenticated",
  user: {
    id: 9,
    username: "admin.user",
    role: "admin",
    is_active: true,
    created_at: "2026-11-01T00:00:00Z",
    last_login_at: null,
  },
  login: vi.fn(async () => undefined),
  logout: vi.fn(async () => undefined),
};

const fieldUser: User = {
  id: 2,
  username: "field.user",
  role: "field_user",
  is_active: true,
  created_at: "2026-11-02T09:00:00Z",
  last_login_at: "2026-11-30T08:30:00Z",
};

function page<T>(items: T[]): Page<T> {
  return { items, page: 1, page_size: 20, total: items.length, pages: 1 };
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={adminAuth}>
        <AdminUsersPage />
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Admin users role and status editing", () => {
  beforeEach(() => {
    vi.mocked(fetchUsers).mockResolvedValue(page([fieldUser]));
    vi.mocked(updateUser).mockResolvedValue({
      ...fieldUser,
      role: "admin",
      is_active: false,
    });
  });

  it("prefills the edit form with the current role and state", async () => {
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));

    const roleSelect = screen.getByLabelText("New role") as HTMLSelectElement;
    expect(roleSelect.value).toBe("field_user");
    expect(
      (screen.getByLabelText("Active account") as HTMLInputElement).checked,
    ).toBe(true);
  });

  it("saves a role and status change through the API", async () => {
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("New role"), {
      target: { value: "admin" },
    });
    fireEvent.click(screen.getByLabelText("Active account"));
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(updateUser).toHaveBeenCalledWith(2, {
        role: "admin",
        is_active: false,
      });
    });
    expect(await screen.findByText("Updated field.user.")).toBeInTheDocument();
  });

  it("surfaces a server-side permission error without closing the form", async () => {
    vi.mocked(updateUser).mockRejectedValue(new Error("forbidden"));
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText(/The account could not be updated\./),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
  });
});
