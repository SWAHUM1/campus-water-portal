import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { Alert } from "../components/Alert";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { PhotoImage } from "../components/PhotoImage";
import { useApiData } from "../hooks/useApiData";
import { useGeolocation } from "../hooks/useGeolocation";
import {
  confirmHealthLog,
  createHealthLog,
  fetchAssets,
} from "../services/resources";
import {
  deleteReportDraft,
  getReportDraft,
  newDraftId,
  saveReportDraft,
  type ReportDraft,
} from "../services/drafts";
import type { HealthLog, HealthStatus } from "../types/api";
import { getErrorMessage, isNetworkError } from "../utils/errors";
import { formatAccuracy, formatDateTime, titleCase } from "../utils/format";
import type { Coordinate } from "../utils/geo";

const statusOptions: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];
const acceptedTypes = ["image/jpeg", "image/png", "image/webp"];

interface SelectedPhoto {
  key: string;
  file: File;
  preview: string;
}

function toLocalInput(date: Date): string {
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 16);
}

function toIsoOrEmpty(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString();
}

export function ReportNewPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const assetParam = searchParams.get("asset");
  const draftParam = searchParams.get("draft");
  const geo = useGeolocation();

  const [assetId, setAssetId] = useState(assetParam ?? "");
  const [notes, setNotes] = useState("");
  const [observedAt, setObservedAt] = useState(toLocalInput(new Date()));
  const [photos, setPhotos] = useState<SelectedPhoto[]>([]);
  const [location, setLocation] = useState<Coordinate | null>(null);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [draftId, setDraftId] = useState<string | null>(draftParam);
  const [draftLoading, setDraftLoading] = useState(Boolean(draftParam));
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [createdLog, setCreatedLog] = useState<HealthLog | null>(null);
  const [finalStatus, setFinalStatus] = useState<HealthStatus | "">("");
  const [confirmNotes, setConfirmNotes] = useState("");
  const [confirmAnyway, setConfirmAnyway] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const photosRef = useRef<SelectedPhoto[]>([]);
  photosRef.current = photos;

  useEffect(() => {
    return () => {
      photosRef.current.forEach((photo) => URL.revokeObjectURL(photo.preview));
    };
  }, []);

  const { data, error: loadError, loading, reload } = useApiData(
    () => fetchAssets({ page_size: 100, is_active: true }),
    [],
  );

  useEffect(() => {
    if (!draftParam) {
      setDraftLoading(false);
      return;
    }
    let active = true;
    setDraftLoading(true);
    getReportDraft(draftParam)
      .then((draft) => {
        if (!active) return;
        if (!draft) {
          setError("The saved draft could not be found in this browser.");
          return;
        }
        setDraftId(draft.id);
        setAssetId(draft.assetId === null ? "" : String(draft.assetId));
        setNotes(draft.notes);
        setObservedAt(
          draft.observedAt
            ? toLocalInput(new Date(draft.observedAt))
            : toLocalInput(new Date()),
        );
        setLocation(
          draft.latitude !== null && draft.longitude !== null
            ? { latitude: draft.latitude, longitude: draft.longitude }
            : null,
        );
        setAccuracy(draft.locationAccuracyM);
        const restored = draft.photos.map((photo, index) => ({
          key: `draft-${index}-${newDraftId()}`,
          file: new File([photo.blob], photo.name, {
            type: photo.type || "image/jpeg",
          }),
          preview: URL.createObjectURL(photo.blob),
        }));
        setPhotos(restored);
        setNotice("Saved draft restored. Review the photos and location before uploading.");
      })
      .catch(() => {
        if (active) setError("The saved draft could not be opened in this browser.");
      })
      .finally(() => {
        if (active) setDraftLoading(false);
      });
    return () => {
      active = false;
    };
  }, [draftParam]);

  const selectedAsset = data?.items.find((asset) => String(asset.id) === assetId);

  const buildDraft = (queued: boolean): ReportDraft => ({
    id: draftId ?? newDraftId(),
    assetId: assetId ? Number(assetId) : null,
    assetLabel: selectedAsset
      ? `${selectedAsset.name} (${selectedAsset.asset_code})`
      : assetId
        ? `Asset ${assetId}`
        : "",
    notes,
    observedAt: toIsoOrEmpty(observedAt),
    latitude: location?.latitude ?? null,
    longitude: location?.longitude ?? null,
    locationAccuracyM: accuracy,
    photos: photos.map((photo) => ({
      name: photo.file.name,
      type: photo.file.type,
      blob: photo.file,
    })),
    createdAt: new Date().toISOString(),
    queued,
  });

  const persistDraft = async (queued: boolean): Promise<string> => {
    const draft = buildDraft(queued);
    await saveReportDraft(draft);
    setDraftId(draft.id);
    return draft.id;
  };

  const handleSaveDraft = async () => {
    setError(null);
    setNotice(null);
    if (!assetId && photos.length === 0 && !notes.trim()) {
      setError("Choose an asset, add a photo, or write a note before saving a draft.");
      return;
    }
    setSavingDraft(true);
    try {
      await persistDraft(false);
      setNotice("Draft saved on this device. Open Reports to resume or upload it.");
    } catch {
      setError("The draft could not be saved. Browser storage may be unavailable or full.");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length === 0) return;
    setError(null);
    const remaining = 5 - photos.length;
    if (remaining <= 0) {
      setError("A report can contain at most 5 photos.");
      return;
    }
    const accepted = files
      .filter((file) => acceptedTypes.includes(file.type))
      .slice(0, remaining);
    if (accepted.length < files.length) {
      setError("Only JPEG, PNG, and WebP photos were added. A report can contain at most 5 photos.");
    }
    const next = accepted.map((file) => ({
      key: newDraftId(),
      file,
      preview: URL.createObjectURL(file),
    }));
    setPhotos((current) => [...current, ...next]);
  };

  const removePhoto = (key: string) => {
    setPhotos((current) => {
      const photo = current.find((item) => item.key === key);
      if (photo) URL.revokeObjectURL(photo.preview);
      return current.filter((item) => item.key !== key);
    });
  };

  const handleLocate = async () => {
    const position = await geo.request();
    if (!position) return;
    setLocation({ latitude: position.latitude, longitude: position.longitude });
    setAccuracy(position.accuracy);
  };

  const clearPhotos = () => {
    photos.forEach((photo) => URL.revokeObjectURL(photo.preview));
    setPhotos([]);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    if (!assetId) {
      setError("Select the asset that this report describes.");
      return;
    }
    if (photos.length === 0) {
      setError("Add at least one photo of the asset.");
      return;
    }
    if (!navigator.onLine) {
      try {
        await persistDraft(true);
        setNotice("You are offline. The report was saved as a queued draft on this device.");
      } catch {
        setError("The report could not be saved offline. Check browser storage and try again.");
      }
      return;
    }

    setSubmitting(true);
    try {
      const log = await createHealthLog({
        assetId: Number(assetId),
        photos: photos.map((photo) => photo.file),
        observedAt: toIsoOrEmpty(observedAt) || undefined,
        latitude: location?.latitude,
        longitude: location?.longitude,
        locationAccuracyM: accuracy ?? undefined,
        notes: notes.trim() || undefined,
      });
      if (draftId) {
        await deleteReportDraft(draftId).catch(() => undefined);
      }
      setDraftId(null);
      setCreatedLog(log);
      setFinalStatus(
        log.ai.status === "ok" && log.ai.label ? log.ai.label : "",
      );
      setConfirmNotes(log.notes ?? "");
      setNotice(
        "Evidence uploaded. Choose the human-confirmed status to finish the report.",
      );
      clearPhotos();
    } catch (reason) {
      if (isNetworkError(reason)) {
        try {
          await persistDraft(true);
          setNotice("The server could not be reached. The report was saved as a queued draft.");
        } catch {
          setError("The report could not be uploaded or saved offline.");
        }
      } else {
        setError(getErrorMessage(reason));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const resetForm = () => {
    setAssetId("");
    setNotes("");
    setObservedAt(toLocalInput(new Date()));
    setPhotos([]);
    setLocation(null);
    setAccuracy(null);
    setDraftId(null);
    setCreatedLog(null);
    setFinalStatus("");
    setConfirmNotes("");
    setConfirmAnyway(false);
    setError(null);
    setNotice(null);
    navigate("/reports/new", { replace: true });
  };

  const handleConfirm = async () => {
    if (!createdLog) return;
    if (!finalStatus) {
      setError("Choose the final human-confirmed status.");
      return;
    }
    setError(null);
    setNotice(null);
    setConfirming(true);
    try {
      const log = await confirmHealthLog(createdLog.id, {
        final_status: finalStatus,
        notes: confirmNotes.trim() || undefined,
        confirm_anyway: confirmAnyway,
      });
      setCreatedLog(log);
      setNotice(
        log.ticket
          ? `Report confirmed. Ticket ${log.ticket.ticket_number} was created.`
          : "Report confirmed and shared with the campus.",
      );
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setConfirming(false);
    }
  };

  if (draftLoading || loading) {
    return <LoadingPanel label={draftLoading ? "Restoring saved draft" : "Loading assets"} />;
  }

  if (loadError || !data) {
    return <ErrorState message={loadError ?? "Assets are unavailable."} onRetry={reload} />;
  }

  if (data.items.length === 0) {
    return (
      <>
        <PageHeader title="New field report" description="Submit photo evidence for a water asset." />
        <EmptyState
          mark="0"
          title="No active assets"
          description="Register an asset before submitting a field report."
          action={
            <Link className="button button-primary" to="/assets/new">
              Register an asset
            </Link>
          }
        />
      </>
    );
  }

  const reviewNeedsConfirmAnyway =
    createdLog?.ai.status === "ok" && createdLog.ai.needs_review;

  return (
    <>
      <PageHeader
        title={createdLog ? "Confirm the report" : "New field report"}
        description={
          createdLog
            ? "The photos are stored. A human must confirm the final condition label."
            : "Capture 1–5 photos, record the asset location, and submit evidence for human review."
        }
        actions={
          <Link className="button button-secondary" to="/reports">
            Back to reports
          </Link>
        }
      />

      {error ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="error">{error}</Alert>
        </div>
      ) : null}
      {notice ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone={createdLog?.review_status === "confirmed" ? "success" : "info"}>
            {notice}
          </Alert>
        </div>
      ) : null}

      {createdLog ? (
        <div className="detail-grid">
          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Evidence and AI advisory</h2>
                <p className="card-subtitle">
                  Report #{createdLog.id} · {formatDateTime(createdLog.observed_at)}
                </p>
              </div>
              <span className={`badge ${createdLog.review_status === "confirmed" ? "badge-success" : "badge-warning"}`}>
                {titleCase(createdLog.review_status)}
              </span>
            </div>
            <div className="card-body stack">
              <div className="detail-note">
                <strong>Asset</strong>
                <p>
                  {createdLog.asset_name ?? `Asset ${createdLog.asset_id}`}{" "}
                  <span className="mono">{createdLog.asset_code}</span>
                </p>
              </div>
              <div className="ai-panel">
                <strong>AI suggestion</strong>
                {createdLog.ai.status === "ok" && createdLog.ai.label ? (
                  <p>
                    {titleCase(createdLog.ai.label)} ·{" "}
                    {Math.round((createdLog.ai.confidence ?? 0) * 100)}% confidence
                    {createdLog.ai.needs_review ? " · below review threshold" : ""}
                  </p>
                ) : (
                  <p>
                    AI suggestion is unavailable for this report. Confirm the observed status
                    from the photo evidence yourself.
                  </p>
                )}
                {createdLog.ai.status === "ok" &&
                createdLog.ai.model_version?.includes("demo") ? (
                  <p className="ai-demo-warning">
                    Demo model trained on web images. It is not campus-validated, so treat the
                    suggestion as a hint and confirm the real condition yourself.
                  </p>
                ) : null}
                <p className="form-hint">
                  AI is advisory. Your confirmed label is what the portal records and reports.
                </p>
                <div className="ai-evidence">
                  <strong>Uploaded photo evidence</strong>
                  {createdLog.photos.length > 0 ? (
                    <div className="photo-grid">
                      {createdLog.photos.map((photo, index) => (
                        <PhotoImage
                          key={photo.id}
                          photo={photo}
                          alt={`Report photo ${index + 1}`}
                          className="photo-thumb"
                        />
                      ))}
                    </div>
                  ) : (
                    <p>No photo is attached to this report.</p>
                  )}
                </div>
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Human confirmation</h2>
                <p className="card-subtitle">
                  Confirming blocked or overflow creates a maintenance ticket.
                </p>
              </div>
            </div>
            <div className="card-body stack">
              {createdLog.review_status === "confirmed" ? (
                <>
                  <Alert tone="success" title="Report confirmed">
                    {createdLog.ticket
                      ? `Ticket ${createdLog.ticket.ticket_number} is ${titleCase(createdLog.ticket.status)}.`
                      : "No ticket was required for this status."}
                  </Alert>
                  <div className="form-actions">
                    <Link className="button button-secondary" to={`/reports/${createdLog.id}`}>
                      Open report
                    </Link>
                    <button
                      className="button button-primary"
                      type="button"
                      onClick={resetForm}
                    >
                      Start another report
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <div className="form-field">
                    <label className="form-label" htmlFor="final-status">
                      Final status
                    </label>
                    <select
                      className="select"
                      id="final-status"
                      value={finalStatus}
                      onChange={(event) =>
                        setFinalStatus(event.target.value as HealthStatus | "")
                      }
                    >
                      <option value="">Choose the confirmed label</option>
                      {statusOptions.map((option) => (
                        <option key={option} value={option}>
                          {titleCase(option)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="form-field">
                    <label className="form-label" htmlFor="confirm-notes">
                      Confirmation notes
                    </label>
                    <textarea
                      className="textarea"
                      id="confirm-notes"
                      rows={4}
                      value={confirmNotes}
                      onChange={(event) => setConfirmNotes(event.target.value)}
                      maxLength={4000}
                    />
                  </div>
                  {reviewNeedsConfirmAnyway ? (
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={confirmAnyway}
                        onChange={(event) => setConfirmAnyway(event.target.checked)}
                      />
                      Confirm despite the low-confidence AI suggestion.
                    </label>
                  ) : null}
                  <div className="form-actions">
                    <button
                      className="button button-primary"
                      type="button"
                      onClick={() => {
                        void handleConfirm();
                      }}
                      disabled={confirming || !finalStatus}
                    >
                      {confirming ? "Confirming…" : "Confirm report"}
                    </button>
                    <Link className="button button-ghost" to={`/reports/${createdLog.id}`}>
                      Review later
                    </Link>
                  </div>
                </>
              )}
            </div>
          </section>
        </div>
      ) : (
        <form className="detail-grid" onSubmit={handleSubmit}>
          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Report details</h2>
                <p className="card-subtitle">Choose the asset and describe what you observed.</p>
              </div>
            </div>
            <div className="card-body form">
              <div className="form-field">
                <label className="form-label" htmlFor="report-asset">
                  Asset
                </label>
                <select
                  className="select"
                  id="report-asset"
                  value={assetId}
                  onChange={(event) => setAssetId(event.target.value)}
                  required
                >
                  <option value="">Select an asset</option>
                  {data.items.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.name} ({asset.asset_code}) · {asset.campus_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="observed-at">
                  Observed at
                </label>
                <input
                  className="input"
                  id="observed-at"
                  type="datetime-local"
                  value={observedAt}
                  onChange={(event) => setObservedAt(event.target.value)}
                />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="report-notes">
                  Field notes
                </label>
                <textarea
                  className="textarea"
                  id="report-notes"
                  rows={4}
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                  placeholder="Water level, debris, flow, access notes…"
                  maxLength={4000}
                />
              </div>
              <div className="location-summary">
                <span>
                  <strong>Report location</strong>
                  {location
                    ? `${location.latitude.toFixed(6)}, ${location.longitude.toFixed(6)}`
                    : "Asset location will be used"}
                </span>
                <span>
                  <strong>GPS accuracy</strong>
                  {formatAccuracy(accuracy)}
                </span>
              </div>
              <button
                className="button button-secondary"
                type="button"
                onClick={() => {
                  void handleLocate();
                }}
                disabled={geo.status === "locating"}
              >
                {geo.status === "locating" ? "Locating…" : "Use current location"}
              </button>
              {geo.error ? <Alert tone="warning">{geo.error}</Alert> : null}
              <p className="form-hint">
                Photos are re-encoded to strip EXIF and faces/plates are blurred best-effort
                before storage. Photograph from a safe distance.
              </p>
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Photos</h2>
                <p className="card-subtitle">1–5 JPEG, PNG, or WebP photos, up to 10 MB each.</p>
              </div>
            </div>
            <div className="card-body stack">
              <div className="photo-actions">
                <label className={`button button-secondary ${photos.length >= 5 ? "button-disabled" : ""}`}>
                  Take photo
                  <input
                    className="visually-hidden"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    capture="environment"
                    onChange={handleFiles}
                    disabled={photos.length >= 5}
                  />
                </label>
                <label className={`button button-secondary ${photos.length >= 5 ? "button-disabled" : ""}`}>
                  Choose photos
                  <input
                    className="visually-hidden"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    multiple
                    onChange={handleFiles}
                    disabled={photos.length >= 5}
                  />
                </label>
              </div>
              {photos.length === 0 ? (
                <EmptyState
                  mark="▧"
                  title="No photos added"
                  description="Add at least one photo before uploading the report."
                />
              ) : (
                <div className="photo-grid">
                  {photos.map((photo, index) => (
                    <div className="photo-preview" key={photo.key}>
                      <img src={photo.preview} alt={`Selected photo ${index + 1}`} />
                      <button
                        className="button button-ghost button-small"
                        type="button"
                        onClick={() => removePhoto(photo.key)}
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <div className="form-actions">
                <button
                  className="button button-secondary"
                  type="button"
                  onClick={() => {
                    void handleSaveDraft();
                  }}
                  disabled={savingDraft || submitting}
                >
                  {savingDraft ? "Saving…" : "Save draft"}
                </button>
                <button className="button button-primary" type="submit" disabled={submitting}>
                  {submitting ? "Uploading evidence…" : "Upload for review"}
                </button>
              </div>
              {draftId ? (
                <p className="form-hint">
                  This report is linked to a saved draft. It is removed after a successful
                  upload.
                </p>
              ) : null}
            </div>
          </section>
        </form>
      )}
    </>
  );
}
