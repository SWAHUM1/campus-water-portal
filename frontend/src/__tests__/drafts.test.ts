import "fake-indexeddb/auto";

import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  deleteReportDraft,
  getReportDraft,
  listReportDrafts,
  saveReportDraft,
  submitReportDraft,
} from "../services/drafts";
import type { ReportDraft } from "../services/drafts";
import { createHealthLog } from "../services/resources";
import type { HealthLog } from "../types/api";

vi.mock("../services/resources", () => ({
  createHealthLog: vi.fn(),
}));

function draft(id: string, queued = false): ReportDraft {
  return {
    id,
    assetId: 5,
    assetLabel: "Library drain (DRAIN-5)",
    notes: "Water backing up",
    observedAt: "2026-11-30T10:00:00.000Z",
    latitude: 12.9,
    longitude: 77.5,
    locationAccuracyM: 8,
    photos: [
      {
        name: "drain.jpg",
        type: "image/jpeg",
        blob: new Blob(["photo"], { type: "image/jpeg" }),
      },
    ],
    createdAt: "2026-11-30T10:01:00.000Z",
    queued,
  };
}

const createdLog = {
  id: 42,
  asset_id: 5,
  asset_code: "DRAIN-5",
  asset_name: "Library drain",
  reported_by: { id: 1, username: "field.user" },
  observed_at: "2026-11-30T10:00:00.000Z",
  location: { latitude: 12.9, longitude: 77.5 },
  location_accuracy_m: 8,
  status: null,
  notes: "Water backing up",
  ai_label: null,
  ai_conf: null,
  model_version: null,
  label_corrected: false,
  review_status: "pending",
  confirmed_by: null,
  confirmed_at: null,
  created_at: "2026-11-30T10:01:00.000Z",
  updated_at: "2026-11-30T10:01:00.000Z",
  photos: [],
  ai: {
    status: "unavailable",
    label: null,
    confidence: null,
    needs_review: true,
    model_version: null,
  },
  ticket: null,
} satisfies HealthLog;

describe("report drafts", () => {
  beforeEach(async () => {
    vi.mocked(createHealthLog).mockReset();
    const existing = await listReportDrafts();
    await Promise.all(existing.map((item) => deleteReportDraft(item.id)));
  });

  it("stores, restores, and deletes a draft with photo blobs", async () => {
    await saveReportDraft(draft("draft-1", true));

    const restored = await getReportDraft("draft-1");
    expect(restored?.assetLabel).toBe("Library drain (DRAIN-5)");
    expect(restored?.queued).toBe(true);
    expect(restored?.photos[0].name).toBe("drain.jpg");
    expect(restored?.photos[0].type).toBe("image/jpeg");

    await deleteReportDraft("draft-1");
    expect(await getReportDraft("draft-1")).toBeUndefined();
  });

  it("submits a draft through the normal health-log endpoint and removes it", async () => {
    vi.mocked(createHealthLog).mockResolvedValue(createdLog);
    await saveReportDraft(draft("draft-2", true));

    const log = await submitReportDraft(draft("draft-2", true));

    expect(log.id).toBe(42);
    expect(createHealthLog).toHaveBeenCalledTimes(1);
    const input = vi.mocked(createHealthLog).mock.calls[0][0];
    expect(input.assetId).toBe(5);
    expect(input.photos[0].name).toBe("drain.jpg");
    expect(input.latitude).toBe(12.9);
    expect(input.locationAccuracyM).toBe(8);
    expect(await getReportDraft("draft-2")).toBeUndefined();
  });
});
