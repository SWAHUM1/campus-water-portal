import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { AssetNewPage } from "../pages/AssetNewPage";
import {
  createAsset,
  fetchAssetTypes,
  fetchCampuses,
} from "../services/resources";
import type { Asset, AssetType, Campus, Page } from "../types/api";
import type { Coordinate } from "../utils/geo";

vi.mock("../services/resources", () => ({
  fetchCampuses: vi.fn(),
  fetchAssetTypes: vi.fn(),
  createAsset: vi.fn(),
}));

vi.mock("../components/LocationPicker", () => ({
  LocationPicker: ({ onPick }: { onPick: (value: Coordinate) => void }) => (
    <button
      type="button"
      onClick={() => onPick({ latitude: 12.91, longitude: 77.51 })}
    >
      Pick location
    </button>
  ),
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

const campusesPage: Page<Campus> = {
  items: [campus],
  page: 1,
  page_size: 100,
  total: 1,
  pages: 1,
};

const typesPage: Page<AssetType> = {
  items: [assetType],
  page: 1,
  page_size: 100,
  total: 1,
  pages: 1,
};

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

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/assets/new"]}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route path="/assets/new" element={<AssetNewPage />} />
          <Route path="/assets/:assetId" element={<div>Asset detail</div>} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("AssetNewPage", () => {
  beforeEach(() => {
    vi.mocked(fetchCampuses).mockResolvedValue(campusesPage);
    vi.mocked(fetchAssetTypes).mockResolvedValue(typesPage);
    vi.mocked(createAsset).mockResolvedValue({ id: 9 } as Asset);
  });

  it("registers an asset with a map-picked coordinate and no GPS accuracy", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByLabelText("Asset type")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Asset code"), {
      target: { value: "DRAIN-9" },
    });
    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "New drain" },
    });
    fireEvent.change(screen.getByLabelText("Asset type"), {
      target: { value: "1" },
    });
    fireEvent.change(screen.getByLabelText("Campus"), {
      target: { value: "1" },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Pick location" }));
    fireEvent.click(screen.getByRole("button", { name: "Register asset" }));

    await waitFor(() => {
      expect(createAsset).toHaveBeenCalledWith({
        asset_code: "DRAIN-9",
        name: "New drain",
        asset_type_id: 1,
        campus_id: 1,
        description: null,
        notes: null,
        latitude: 12.91,
        longitude: 77.51,
        location_accuracy_m: null,
      });
    });
    expect(await screen.findByText("Asset detail")).toBeInTheDocument();
  });
});
