import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { AdminDuplicatesPage } from "../pages/AdminDuplicatesPage";
import {
  fetchDuplicates,
  reviewDuplicate,
  scanDuplicates,
} from "../services/resources";
import type { DuplicateCandidate, DuplicateListResponse } from "../types/api";

vi.mock("../services/resources", () => ({
  fetchDuplicates: vi.fn(),
  reviewDuplicate: vi.fn(),
  scanDuplicates: vi.fn(),
}));

const auth: AuthContextValue = {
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

const candidate: DuplicateCandidate = {
  id: 11,
  kind: "photo",
  status: "pending",
  similarity: 0.875,
  details: { hamming_distance: 8, asset_distance_m: 2.4 },
  created_at: "2026-11-30T10:00:00Z",
  reviewed_by: null,
  reviewed_at: null,
  photo_a: {
    id: 101,
    health_log_id: 41,
    asset_id: 5,
    asset_code: "DRN-5",
    asset_name: "Library drain",
    is_primary: true,
    created_at: "2026-11-30T09:00:00Z",
    preview_url: "https://storage.test/a.jpg",
  },
  photo_b: {
    id: 102,
    health_log_id: 42,
    asset_id: 6,
    asset_code: "DRN-6",
    asset_name: "Gate drain",
    is_primary: true,
    created_at: "2026-11-30T09:10:00Z",
    preview_url: null,
  },
  asset_a: null,
  asset_b: null,
};

const list: DuplicateListResponse = {
  items: [candidate],
  total: 1,
  page: 1,
  page_size: 20,
};

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={auth}>
        <AdminDuplicatesPage />
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Admin duplicate review", () => {
  beforeEach(() => {
    vi.mocked(fetchDuplicates).mockResolvedValue(list);
    vi.mocked(scanDuplicates).mockResolvedValue({
      scanned_photos: 4,
      scanned_assets: 2,
      new_photo_candidates: 1,
      new_asset_candidates: 0,
    });
    vi.mocked(reviewDuplicate).mockResolvedValue({
      ...candidate,
      status: "confirmed",
      reviewed_by: 9,
      reviewed_at: "2026-11-30T10:05:00Z",
    });
  });

  it("shows a candidate and records an explicit review decision", async () => {
    renderPage();

    expect(await screen.findByText("DRN-5 / DRN-6")).toBeInTheDocument();
    expect(screen.getByText(/88% similar/)).toBeInTheDocument();
    expect(screen.getByText("8 bit hash distance")).toBeInTheDocument();
    expect(
      screen.getByAltText("Duplicate candidate 1"),
    ).toHaveAttribute("src", "https://storage.test/a.jpg");

    fireEvent.click(screen.getByRole("button", { name: "Confirm duplicate" }));

    await waitFor(() => {
      expect(reviewDuplicate).toHaveBeenCalledWith(11, "confirmed");
      expect(screen.getByText("Confirmed candidate #11.")).toBeInTheDocument();
    });
  });

  it("runs a scan and reports the new candidate counts", async () => {
    renderPage();
    expect(await screen.findByText("Candidates")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Run scan" }));

    await waitFor(() => {
      expect(scanDuplicates).toHaveBeenCalled();
      expect(
        screen.getByText(
          "Scanned 4 photos and 2 assets. Found 1 new photo and 0 new asset candidates.",
        ),
      ).toBeInTheDocument();
    });
  });
});
