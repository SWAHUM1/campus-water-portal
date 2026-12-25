import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { TicketDetailPage } from "../pages/TicketDetailPage";
import {
  acknowledgeTicket,
  assignTicket,
  closeTicket,
  commentTicket,
  createMaintenance,
  fetchMaintenance,
  fetchTicket,
  fetchTicketTimeline,
  fetchUsers,
  resolveTicket,
  updateTicket,
} from "../services/resources";
import type {
  Maintenance,
  Page,
  Ticket,
  TicketEvent,
  TicketTimeline,
  User,
} from "../types/api";

vi.mock("../services/resources", () => ({
  acknowledgeTicket: vi.fn(),
  assignTicket: vi.fn(),
  closeTicket: vi.fn(),
  commentTicket: vi.fn(),
  createMaintenance: vi.fn(),
  fetchMaintenance: vi.fn(),
  fetchTicket: vi.fn(),
  fetchTicketTimeline: vi.fn(),
  fetchUsers: vi.fn(),
  resolveTicket: vi.fn(),
  updateTicket: vi.fn(),
}));

const admin: User = {
  id: 9,
  username: "admin.user",
  role: "admin",
  is_active: true,
  created_at: "2026-11-01T00:00:00Z",
  last_login_at: null,
};

const fieldUser: User = {
  id: 2,
  username: "field.user",
  role: "field_user",
  is_active: true,
  created_at: "2026-11-01T00:00:00Z",
  last_login_at: null,
};

const ticket: Ticket = {
  id: 3,
  ticket_number: "CWP-000003",
  health_log_id: 42,
  asset_id: 5,
  asset_code: "DRAIN-5",
  asset_name: "Library drain",
  title: "DRAIN-5: blocked",
  description: "Blocked by debris",
  status: "open",
  priority: "high",
  created_by: 2,
  assigned_to: null,
  assigned_to_username: null,
  created_at: "2026-11-30T10:00:00Z",
  acknowledged_at: null,
  resolved_at: null,
  closed_at: null,
  due_at: "2026-12-01T10:00:00Z",
  resolution_notes: null,
  updated_at: "2026-11-30T10:00:00Z",
};

const createdEvent: TicketEvent = {
  id: 10,
  ticket_id: 3,
  actor_id: 2,
  event_type: "created",
  from_status: null,
  to_status: "open",
  note: "Ticket created from confirmed health log.",
  metadata: null,
  created_at: "2026-11-30T10:00:00Z",
};

const timeline: TicketTimeline = { items: [createdEvent] };

const maintenance: Maintenance = {
  id: 8,
  asset_id: 5,
  asset_code: "DRAIN-5",
  ticket_id: 3,
  performed_by: 2,
  performed_by_username: "field.user",
  activity_type: "cleaning",
  description: "Cleared leaves",
  performed_at: "2026-11-30T12:00:00Z",
  created_at: "2026-11-30T12:00:00Z",
};

function page<T>(items: T[]): Page<T> {
  return { items, page: 1, page_size: 20, total: items.length, pages: 1 };
}

function authFor(user: User): AuthContextValue {
  return {
    status: "authenticated",
    user,
    login: vi.fn(async () => undefined),
    logout: vi.fn(async () => undefined),
  };
}

function renderRoute(user: User) {
  return render(
    <MemoryRouter initialEntries={["/tickets/3"]}>
      <AuthContext.Provider value={authFor(user)}>
        <Routes>
          <Route path="/tickets/:ticketId" element={<TicketDetailPage />} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Phase 9 ticket actions", () => {
  beforeEach(() => {
    vi.mocked(fetchTicket).mockResolvedValue(ticket);
    vi.mocked(fetchTicketTimeline).mockResolvedValue(timeline);
    vi.mocked(fetchMaintenance).mockResolvedValue(page([]));
    vi.mocked(fetchUsers).mockResolvedValue(page([fieldUser]));
    vi.mocked(acknowledgeTicket).mockResolvedValue({
      ...ticket,
      status: "acknowledged",
      acknowledged_at: "2026-11-30T10:05:00Z",
    });
    vi.mocked(resolveTicket).mockResolvedValue({
      ...ticket,
      status: "resolved",
      resolved_at: "2026-11-30T11:00:00Z",
      resolution_notes: "Cleared debris",
    });
    vi.mocked(assignTicket).mockResolvedValue({
      ...ticket,
      assigned_to: fieldUser.id,
      assigned_to_username: fieldUser.username,
    });
    vi.mocked(closeTicket).mockResolvedValue({ ...ticket, status: "closed" });
    vi.mocked(commentTicket).mockResolvedValue(createdEvent);
    vi.mocked(updateTicket).mockResolvedValue({ ...ticket, priority: "critical" });
    vi.mocked(createMaintenance).mockResolvedValue(maintenance);
  });

  it("lets an admin acknowledge an open ticket and shows the timeline", async () => {
    renderRoute(admin);

    expect(
      await screen.findByRole("heading", { name: "CWP-000003" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Ticket created")).toBeInTheDocument();
    expect(screen.getByText("Ticket created from confirmed health log.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Acknowledge ticket" }));

    await waitFor(() => {
      expect(acknowledgeTicket).toHaveBeenCalledWith(3);
      expect(screen.getByText("Ticket acknowledged.")).toBeInTheDocument();
    });
  });

  it("lets an admin assign the ticket to an active user", async () => {
    renderRoute(admin);

    const select = await screen.findByLabelText("Assign to active user");
    await waitFor(() => {
      expect(screen.getByRole("option", { name: "field.user (Field user)" })).toBeInTheDocument();
    });
    fireEvent.change(select, { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Assign" }));

    await waitFor(() => {
      expect(assignTicket).toHaveBeenCalledWith(3, 2);
      expect(screen.getByText("Ticket assigned.")).toBeInTheDocument();
    });
  });

  it("lets an assigned field user resolve the ticket", async () => {
    vi.mocked(fetchTicket).mockResolvedValue({
      ...ticket,
      assigned_to: fieldUser.id,
      assigned_to_username: fieldUser.username,
    });
    renderRoute(fieldUser);

    fireEvent.change(await screen.findByLabelText("Resolution notes"), {
      target: { value: "Cleared debris" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Resolve ticket" }));

    await waitFor(() => {
      expect(resolveTicket).toHaveBeenCalledWith(3, "Cleared debris");
      expect(screen.getByText("Ticket resolved.")).toBeInTheDocument();
    });
  });

  it("keeps unassigned field users read-only", async () => {
    renderRoute(fieldUser);

    expect(await screen.findByText(/Read-only view/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Acknowledge ticket" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Resolve ticket" }),
    ).not.toBeInTheDocument();
  });

  it("records maintenance from the ticket detail page", async () => {
    renderRoute(admin);

    fireEvent.change(await screen.findByLabelText("Activity"), {
      target: { value: "cleaning" },
    });
    fireEvent.change(screen.getByLabelText("Work notes"), {
      target: { value: "Cleared leaves" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save maintenance" }));

    await waitFor(() => {
      expect(createMaintenance).toHaveBeenCalledWith({
        asset_id: 5,
        ticket_id: 3,
        activity_type: "cleaning",
        description: "Cleared leaves",
        performed_at: undefined,
      });
      expect(screen.getByText("Maintenance record saved.")).toBeInTheDocument();
    });
  });
});
