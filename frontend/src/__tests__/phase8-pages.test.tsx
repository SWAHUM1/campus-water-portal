import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { AdminCampusesPage } from "../pages/AdminCampusesPage";
import { AnalyticsPage } from "../pages/AnalyticsPage";
import { NotificationsPage } from "../pages/NotificationsPage";
import {
  fetchAnalyticsSummary,
  fetchCampuses,
  fetchClassDistribution,
  fetchCoverage,
  fetchLoggingSpeed,
  fetchNotifications,
  fetchResponseTimes,
  fetchRiskRanking,
  fetchTrends,
  markAllNotificationsRead,
  markNotificationRead,
  updateCampus,
} from "../services/resources";
import type {
  AnalyticsSummary,
  Campus,
  ClassDistribution,
  Coverage,
  LoggingSpeed,
  Notification,
  Page,
  ResponseTimes,
  RiskRankingResponse,
  Trends,
} from "../types/api";

vi.mock("../services/resources", () => ({
  fetchAnalyticsSummary: vi.fn(),
  fetchCampuses: vi.fn(),
  fetchClassDistribution: vi.fn(),
  fetchCoverage: vi.fn(),
  fetchLoggingSpeed: vi.fn(),
  fetchNotifications: vi.fn(),
  fetchResponseTimes: vi.fn(),
  fetchRiskRanking: vi.fn(),
  fetchTrends: vi.fn(),
  markAllNotificationsRead: vi.fn(),
  markNotificationRead: vi.fn(),
  updateCampus: vi.fn(),
}));

vi.mock("react-chartjs-2", () => ({
  Doughnut: () => <div data-testid="doughnut-chart" />,
  Line: () => <div data-testid="line-chart" />,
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

const campus: Campus = {
  id: 1,
  code: "MAIN",
  name: "Main campus",
  description: null,
  boundary: null,
  center: { latitude: 12.9, longitude: 77.5 },
  default_zoom: 16,
  total_known_assets: 10,
  is_active: true,
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
};

const summary: AnalyticsSummary = {
  campus_id: null,
  from_date: "2026-11-01",
  to_date: "2026-11-30",
  active_assets: 10,
  assets_logged: 2,
  confirmed_logs: 4,
  pending_logs: 1,
  problem_logs: 2,
  open_tickets: 1,
  resolved_tickets: 2,
  weather_status: "ok",
  generated_at: "2026-11-30T10:00:00Z",
};

const coverage: Coverage = {
  items: [
    {
      campus_id: 1,
      campus_code: "MAIN",
      campus_name: "Main campus",
      total_known_assets: 10,
      registered_assets: 10,
      logged_assets: 2,
      coverage: 0.2,
      configuration_required: false,
    },
  ],
  registered_assets: 10,
  logged_assets: 2,
  total_known_assets: 10,
  coverage: 0.2,
  configuration_required: false,
};

const trends: Trends = {
  campus_id: null,
  from_date: "2026-11-29",
  to_date: "2026-11-30",
  granularity: "day",
  items: [
    { period: "2026-11-29", logs: 1, tickets: 0 },
    { period: "2026-11-30", logs: 3, tickets: 2 },
  ],
};

const distribution: ClassDistribution = {
  campus_id: null,
  from_date: "2026-11-01",
  to_date: "2026-11-30",
  total: 4,
  items: [
    { status: "clear", count: 1, share: 0.25 },
    { status: "partial", count: 1, share: 0.25 },
    { status: "blocked", count: 1, share: 0.25 },
    { status: "overflow", count: 1, share: 0.25 },
  ],
};

const responseTimes: ResponseTimes = {
  campus_id: null,
  from_date: "2026-11-01",
  to_date: "2026-11-30",
  created_tickets: 2,
  acknowledged_tickets: 2,
  resolved_tickets: 1,
  mean_acknowledge_seconds: 600,
  median_acknowledge_seconds: 600,
  mean_resolve_seconds: 3600,
  median_resolve_seconds: 3600,
};

const speed: LoggingSpeed = {
  campus_id: null,
  from_date: "2026-11-01",
  to_date: "2026-11-30",
  confirmed_logs: 4,
  ai_suggested_logs: 2,
  ai_accepted_logs: 1,
  ai_acceptance_rate: 0.5,
  mean_observation_to_upload_seconds: 900,
  median_observation_to_upload_seconds: 800,
  available: true,
};

const risk: RiskRankingResponse = {
  items: [
    {
      asset_id: 5,
      asset_code: "DRN-5",
      asset_name: "Library drain",
      campus_id: 1,
      asset_type_id: 1,
      risk: 0.74,
      risk_band: "high",
      scored_at: "2026-11-30T00:00:00Z",
      model_version: "rules-v1",
      top_factors: {},
      features: {},
    },
  ],
  total: 1,
  scored_at: "2026-11-30T00:00:00Z",
  model_version: "rules-v1",
};

const notification: Notification = {
  id: 7,
  channel: "in_app",
  event_type: "ticket.created",
  ticket_id: 3,
  health_log_id: 42,
  title: "New blocked ticket for DRN-5",
  body: "Library drain: blocked reported and confirmed.",
  status: "sent",
  error: null,
  attempts: 0,
  created_at: "2026-11-30T10:00:00Z",
  sent_at: "2026-11-30T10:00:00Z",
  read_at: null,
};

function page<T>(items: T[]): Page<T> {
  return { items, page: 1, page_size: 20, total: items.length, pages: 1 };
}

function renderPage(element: React.ReactNode) {
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={adminAuth}>{element}</AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Phase 8 pages", () => {
  beforeEach(() => {
    vi.mocked(fetchAnalyticsSummary).mockResolvedValue(summary);
    vi.mocked(fetchCoverage).mockResolvedValue(coverage);
    vi.mocked(fetchTrends).mockResolvedValue(trends);
    vi.mocked(fetchClassDistribution).mockResolvedValue(distribution);
    vi.mocked(fetchResponseTimes).mockResolvedValue(responseTimes);
    vi.mocked(fetchLoggingSpeed).mockResolvedValue(speed);
    vi.mocked(fetchRiskRanking).mockResolvedValue(risk);
    vi.mocked(fetchCampuses).mockResolvedValue(page([campus]));
    vi.mocked(fetchNotifications).mockResolvedValue(page([notification]));
    vi.mocked(markNotificationRead).mockResolvedValue({
      ...notification,
      read_at: "2026-11-30T10:05:00Z",
    });
    vi.mocked(markAllNotificationsRead).mockResolvedValue({ updated: 1 });
    vi.mocked(updateCampus).mockResolvedValue({ ...campus, total_known_assets: 12 });
  });

  it("renders analytics charts, coverage, and risk ranking", async () => {
    renderPage(<AnalyticsPage />);

    expect(await screen.findByRole("heading", { name: "Analytics" })).toBeInTheDocument();
    expect(await screen.findByTestId("line-chart")).toBeInTheDocument();
    expect(screen.getByTestId("doughnut-chart")).toBeInTheDocument();
    expect(screen.getAllByText("20%")).not.toHaveLength(0);
    expect(screen.getByText("Library drain")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeInTheDocument();
  });

  it("marks a notification read", async () => {
    renderPage(<NotificationsPage />);

    expect(await screen.findByText("New blocked ticket for DRN-5")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark read" }));

    await waitFor(() => {
      expect(markNotificationRead).toHaveBeenCalledWith(7);
    });
  });

  it("saves a campus coverage denominator", async () => {
    renderPage(<AdminCampusesPage />);

    const input = await screen.findByLabelText("Known asset count for Main campus");
    fireEvent.change(input, { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(updateCampus).toHaveBeenCalledWith(1, { total_known_assets: 12 });
      expect(screen.getByText("Coverage denominator saved.")).toBeInTheDocument();
    });
  });
});
