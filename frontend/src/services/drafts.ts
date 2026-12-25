import { createStore, del, entries, get, set } from "idb-keyval";

import type { HealthLog } from "../types/api";
import { createHealthLog } from "./resources";

export interface DraftPhoto {
  name: string;
  type: string;
  blob: Blob;
}

export interface ReportDraft {
  id: string;
  assetId: number | null;
  assetLabel: string;
  notes: string;
  observedAt: string;
  latitude: number | null;
  longitude: number | null;
  locationAccuracyM: number | null;
  photos: DraftPhoto[];
  createdAt: string;
  queued: boolean;
}

const draftStore = createStore("campus-water-portal", "report-drafts");

export function newDraftId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export async function saveReportDraft(draft: ReportDraft): Promise<void> {
  await set(draft.id, draft, draftStore);
}

export async function getReportDraft(
  draftId: string,
): Promise<ReportDraft | undefined> {
  return get<ReportDraft>(draftId, draftStore);
}

export async function listReportDrafts(): Promise<ReportDraft[]> {
  const rows = await entries<string, ReportDraft>(draftStore);
  return rows
    .map(([, draft]) => draft)
    .sort((left, right) => right.createdAt.localeCompare(left.createdAt));
}

export async function deleteReportDraft(draftId: string): Promise<void> {
  await del(draftId, draftStore);
}

export function draftPhotoToFile(photo: DraftPhoto, index: number): File {
  const name = photo.name || `photo-${index + 1}.jpg`;
  return new File([photo.blob], name, { type: photo.type || "image/jpeg" });
}

export async function submitReportDraft(draft: ReportDraft): Promise<HealthLog> {
  if (draft.assetId === null) {
    throw new Error("The draft has no asset selected.");
  }
  const log = await createHealthLog({
    assetId: draft.assetId,
    photos: draft.photos.map(draftPhotoToFile),
    observedAt: draft.observedAt || undefined,
    latitude: draft.latitude ?? undefined,
    longitude: draft.longitude ?? undefined,
    locationAccuracyM: draft.locationAccuracyM ?? undefined,
    notes: draft.notes || undefined,
  });
  await deleteReportDraft(draft.id);
  return log;
}
