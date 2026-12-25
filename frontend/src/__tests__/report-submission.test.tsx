import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AuthContext,
  type AuthContextValue,
} from "../context/AuthContext";
import { ReportNewPage } from "../pages/ReportNewPage";
import {
  confirmHealthLog,
  createHealthLog,
  fetchAssets,
} from "../services/resources";
import type { Asset, HealthLog, Page } from "../types/api";

vi.mock("../services/resources", () => ({
  fetchAssets: vi.fn(),
  createHealthLog: vi.fn(),
  confirmHealthLog: vi.fn(),
}));

vi.mock("../services/drafts", () => ({
  getReportDraft: vi.fn(),
  saveReportDraft: vi.fn(),
  deleteReportDraft: vi.fn(),
  newDraftId: vi.fn(() => "draft-photo"),
}));

const asset: Asset = {
  id: 5,
  asset_code: "DRAIN-5",
  name: "Library drain",
  asset_type_id: 1,
  asset_type_code: "drain",
  asset_type_name: "Drain",
  campus_id: 1,
  campus_name: "Main campus",
  description: null,
  location: { latitude: 12.9, longitude: 77.5 },
  location_accuracy_m: 6,
  notes: null,
  is_active: true,
  created_by: 1,
  created_by_username: "field.user",
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
  latest_status: "clear",
  latest_status_at: "2026-11-01T00:00:00Z",
  risk: 0.1,
  open_ticket_id: null,
};

const assetsPage: Page<Asset> = {
  items: [asset],
  page: 1,
  page_size: 100,
  total: 1,
  pages: 1,
};

const pendingLog: HealthLog = {
  id: 42,
  asset_id: 5,
  asset_code: "DRAIN-5",
  asset_name: "Library drain",
  reported_by: { id: 1, username: "field.user" },
  observed_at: "2026-11-30T10:00:00Z",
  location: { latitude: 12.9, longitude: 77.5 },
  location_accuracy_m: 6,
  status: null,
  notes: "Water is backing up",
  ai_label: null,
  ai_conf: null,
  model_version: null,
  label_corrected: false,
  review_status: "pending",
  confirmed_by: null,
  confirmed_at: null,
  created_at: "2026-11-30T10:01:00Z",
  updated_at: "2026-11-30T10:01:00Z",
  photos: [
    {
      id: 9,
      is_primary: true,
      content_type: "image/jpeg",
      size_bytes: 1234,
      width: 640,
      height: 480,
      sha256: "a".repeat(64),
      phash: null,
      privacy_blurred: true,
      blur_method: "haar",
      original_filename: "drain.jpg",
      uploaded_by: 1,
      uploaded_by_username: "field.user",
      created_at: "2026-11-30T10:01:00Z",
      url: "https://example.test/report-photo.jpg",
    },
  ],
  ai: {
    status: "ok",
    label: "overflow",
    confidence: 0.82,
    needs_review: false,
    model_version: "demo-web-photo-classifier+drain-blockage-resnet50-v1",
  },
  ticket: null,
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
    <MemoryRouter initialEntries={["/reports/new?asset=5"]}>
      <AuthContext.Provider value={auth}>
        <Routes>
          <Route path="/reports/new" element={<ReportNewPage />} />
          <Route path="/reports/:reportId" element={<div>Report detail</div>} />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("ReportNewPage", () => {
  beforeEach(() => {
    vi.mocked(fetchAssets).mockResolvedValue(assetsPage);
    vi.mocked(createHealthLog).mockResolvedValue(pendingLog);
    vi.mocked(confirmHealthLog).mockResolvedValue({
      ...pendingLog,
      status: "clear",
      review_status: "confirmed",
      confirmed_by: 1,
      confirmed_at: "2026-11-30T10:02:00Z",
    });
    URL.createObjectURL = vi.fn(() => "blob:preview");
    URL.revokeObjectURL = vi.fn();
  });

  it("uploads photo evidence and submits a human confirmation", async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByLabelText("Asset")).toHaveValue("5");
    });

    const fileInput = screen.getByLabelText("Choose photos");
    fireEvent.change(fileInput, {
      target: {
        files: [new File(["image"], "drain.jpg", { type: "image/jpeg" })],
      },
    });
    fireEvent.change(screen.getByLabelText("Field notes"), {
      target: { value: "Water is backing up" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Upload for review" }));

    await waitFor(() => {
      expect(createHealthLog).toHaveBeenCalledTimes(1);
    });
    const input = vi.mocked(createHealthLog).mock.calls[0][0];
    expect(input.assetId).toBe(5);
    expect(input.photos).toHaveLength(1);
    expect(input.notes).toBe("Water is backing up");

    expect(
      await screen.findByRole("heading", { name: "Confirm the report" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Uploaded photo evidence")).toBeInTheDocument();
    expect(screen.getByAltText("Report photo 1")).toBeInTheDocument();
    expect(
      screen.getByText(/Demo model trained on web images/),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Final status"), {
      target: { value: "clear" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm report" }));

    await waitFor(() => {
      expect(confirmHealthLog).toHaveBeenCalledWith(42, {
        final_status: "clear",
        notes: "Water is backing up",
        confirm_anyway: false,
      });
    });
    expect(
      await screen.findByText("Report confirmed and shared with the campus."),
    ).toBeInTheDocument();
  });
});
