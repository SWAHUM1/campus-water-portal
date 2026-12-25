import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { AssetDetailPage } from "../pages/AssetDetailPage";
import { MapPage } from "../pages/MapPage";
import {
  fetchAsset,
  fetchAssetGeoJSON,
  fetchAssetHistory,
  fetchAssetMaintenance,
  fetchAssetTickets,
  fetchAssetTypes,
  fetchAssets,
  fetchCampuses,
} from "../services/resources";
import type {
  Asset,
  AssetGeoJSON,
  AssetType,
  Campus,
  HealthLog,
  Page,
} from "../types/api";

vi.mock("../services/resources", () => ({
  fetchAsset: vi.fn(),
  fetchAssetHistory: vi.fn(),
  fetchAssetTickets: vi.fn(),
  fetchAssetMaintenance: vi.fn(),
  fetchCampuses: vi.fn(),
  fetchAssetTypes: vi.fn(),
  fetchAssetGeoJSON: vi.fn(),
  fetchAssets: vi.fn(),
}));

vi.mock("../components/AssetMap", () => ({
  AssetMap: ({ features }: { features: unknown[] }) => (
    <div data-testid="asset-map">{features.length} map features</div>
  ),
  MapLegend: () => <div>Status legend</div>,
}));

const campus: Campus = {
  id: 1,
  code: "MAIN",
  name: "Main campus",
  description: null,
  boundary: null,
  center: { latitude: 12.9, longitude: 77.5 },
  default_zoom: 16,
  total_known_assets: null,
  is_active: true,
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
};

const assetType: AssetType = {
  id: 1,
  code: "drain",
  name: "Drain",
  description: null,
  is_active: true,
};

const asset: Asset = {
  id: 5,
  asset_code: "DRAIN-5",
  name: "Library drain",
  asset_type_id: 1,
  asset_type_code: "drain",
  asset_type_name: "Drain",
  campus_id: 1,
  campus_name: "Main campus",
  description: "Outside the library",
  location: { latitude: 12.9, longitude: 77.5 },
  location_accuracy_m: 6,
  notes: null,
  is_active: true,
  created_by: 1,
  created_by_username: "field.user",
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
  latest_status: "blocked",
  latest_status_at: "2026-11-30T10:00:00Z",
  risk: 0.74,
  open_ticket_id: 3,
};

const log: HealthLog = {
  id: 42,
  asset_id: 5,
  asset_code: "DRAIN-5",
  asset_name: "Library drain",
  reported_by: { id: 1, username: "field.user" },
  observed_at: "2026-11-30T10:00:00Z",
  location: { latitude: 12.9, longitude: 77.5 },
  location_accuracy_m: 6,
  status: "blocked",
  notes: "Blocked by debris",
  ai_label: null,
  ai_conf: null,
  model_version: null,
  label_corrected: false,
  review_status: "confirmed",
  confirmed_by: 2,
  confirmed_at: "2026-11-30T10:02:00Z",
  created_at: "2026-11-30T10:01:00Z",
  updated_at: "2026-11-30T10:02:00Z",
  photos: [],
  ai: {
    status: "unavailable",
    label: null,
    confidence: null,
    needs_review: true,
    model_version: null,
  },
  ticket: null,
};

function page<T>(items: T[]): Page<T> {
  return { items, page: 1, page_size: 20, total: items.length, pages: 1 };
}

const auth: AuthContextValue = {
  status: "authenticated",
  user: {
    id: 1,
    username: "field.user",
    role: "field_user",
    is_active: true,
    created_at: "2026-11-01T00:00:00Z",
    last_login_at: null,
  },
  login: vi.fn(async () => undefined),
  logout: vi.fn(async () => undefined),
};

function renderRoute(
  initialPath: string,
  routePath: string,
  element: React.ReactNode,
) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route path={routePath} element={element} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Phase 6 pages", () => {
  beforeEach(() => {
    vi.mocked(fetchAsset).mockResolvedValue(asset);
    vi.mocked(fetchAssetHistory).mockResolvedValue(page([log]));
    vi.mocked(fetchAssetTickets).mockResolvedValue(page([]));
    vi.mocked(fetchAssetMaintenance).mockResolvedValue(page([]));
    vi.mocked(fetchCampuses).mockResolvedValue(page([campus]));
    vi.mocked(fetchAssetTypes).mockResolvedValue(page([assetType]));
    vi.mocked(fetchAssets).mockResolvedValue(page([asset]));
    const geo: AssetGeoJSON = {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: { type: "Point", coordinates: [77.5, 12.9] },
          properties: {
            asset_id: 5,
            asset_code: "DRAIN-5",
            name: "Library drain",
            asset_type: "drain",
            latest_status: "blocked",
            latest_status_at: "2026-11-30T10:00:00Z",
            risk: 0.74,
            open_ticket_id: 3,
            is_active: true,
          },
        },
      ],
    };
    vi.mocked(fetchAssetGeoJSON).mockResolvedValue(geo);
  });

  it("renders asset history with a link to the confirmed report", async () => {
    renderRoute("/assets/5", "/assets/:assetId", <AssetDetailPage />);

    expect(
      await screen.findByRole("heading", { name: "Library drain" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("asset-map")).toHaveTextContent("1 map features");
    expect(screen.getByText("Confirmed history")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View report" })).toHaveAttribute(
      "href",
      "/reports/42",
    );
    expect(fetchAssetHistory).toHaveBeenCalledWith(5, { page_size: 20 });
  });

  it("loads GeoJSON features and OpenStreetMap attribution on the map page", async () => {
    renderRoute("/map", "/map", <MapPage />);

    await waitFor(() => {
      expect(fetchAssetGeoJSON).toHaveBeenCalledWith({
        campus_id: undefined,
        asset_type_id: undefined,
        status: undefined,
        bbox: undefined,
        is_active: true,
      });
    });
    expect(await screen.findByText("Campus map")).toBeInTheDocument();
    expect(screen.getByTestId("asset-map")).toHaveTextContent("1 map features");
    expect(screen.getByText(/OpenStreetMap contributors/)).toBeInTheDocument();
  });
});
