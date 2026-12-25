import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Alert } from "../components/Alert";
import { HealthBadge, ReviewBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { PhotoImage } from "../components/PhotoImage";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  confirmHealthLog,
  fetchHealthLog,
  rejectHealthLog,
} from "../services/resources";
import type { HealthStatus } from "../types/api";
import { getErrorMessage } from "../utils/errors";
import {
  formatAccuracy,
  formatCoordinate,
  formatDateTime,
  titleCase,
} from "../utils/format";

const statusOptions: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];

export function ReportDetailPage() {
  const { reportId } = useParams();
  const id = Number(reportId);
  const { user } = useAuth();
  const { data, error, loading, reload } = useApiData(
    () => fetchHealthLog(id),
    [id],
  );
  const [finalStatus, setFinalStatus] = useState<HealthStatus | "">("");
  const [confirmNotes, setConfirmNotes] = useState("");
  const [confirmAnyway, setConfirmAnyway] = useState(false);
  const [rejectNotes, setRejectNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setFinalStatus("");
    setConfirmNotes("");
    setRejectNotes("");
    setConfirmAnyway(false);
  }, [id]);

  useEffect(() => {
    if (!data) return;
    setFinalStatus((current) => current || data.ai.label || data.status || "");
    setConfirmNotes((current) => current || data.notes || "");
  }, [data]);

  if (loading) {
    return <LoadingPanel label="Loading report" />;
  }

  if (error || !data) {
    return <ErrorState message={error ?? "This report is unavailable."} onRetry={reload} />;
  }

  const canReview = data.review_status === "pending" && user?.role !== "viewer";
  const needsConfirmAnyway = data.ai.status === "ok" && data.ai.needs_review;

  const handleConfirm = async () => {
    if (!finalStatus) {
      setActionError("Choose the final human-confirmed status.");
      return;
    }
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const log = await confirmHealthLog(data.id, {
        final_status: finalStatus,
        notes: confirmNotes.trim() || undefined,
        confirm_anyway: confirmAnyway,
      });
      setNotice(
        log.ticket
          ? `Report confirmed. Ticket ${log.ticket.ticket_number} was created.`
          : "Report confirmed and shared with the campus.",
      );
      reload();
    } catch (reason) {
      setActionError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      await rejectHealthLog(data.id, rejectNotes.trim() || undefined);
      setNotice("Report rejected. It is no longer part of the pending review queue.");
      reload();
    } catch (reason) {
      setActionError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title={`Report #${data.id}`}
        description={`${data.asset_name ?? `Asset ${data.asset_id}`} · ${formatDateTime(data.observed_at)}`}
        actions={
          <>
            <Link className="button button-secondary" to="/reports">
              Back to reports
            </Link>
            <Link className="button button-secondary" to={`/assets/${data.asset_id}`}>
              Open asset
            </Link>
            {user?.role !== "viewer" ? (
              <Link className="button button-primary" to={`/reports/new?asset=${data.asset_id}`}>
                New report
              </Link>
            ) : null}
          </>
        }
      />

      {actionError ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="error">{actionError}</Alert>
        </div>
      ) : null}
      {notice ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="success">{notice}</Alert>
        </div>
      ) : null}

      <div className="detail-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Photo evidence</h2>
              <p className="card-subtitle">
                {data.photos.length} photo{data.photos.length === 1 ? "" : "s"} · stored with
                EXIF removed and best-effort privacy blur.
              </p>
            </div>
          </div>
          <div className="card-body">
            {data.photos.length === 0 ? (
              <EmptyState
                mark="▧"
                title="No photos"
                description="This report has no photo evidence attached."
              />
            ) : (
              <div className="photo-grid">
                {data.photos.map((photo, index) => (
                  <figure className="photo-card" key={photo.id}>
                    <PhotoImage
                      photo={photo}
                      alt={`Report photo ${index + 1}`}
                      className="photo-thumb"
                    />
                    <figcaption>
                      {photo.is_primary ? "Primary · " : ""}
                      {photo.width}×{photo.height}
                      {photo.privacy_blurred ? " · blurred" : ""}
                    </figcaption>
                  </figure>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Report record</h2>
              <p className="card-subtitle">Human review and location details.</p>
            </div>
            <div className="inline-badges">
              <HealthBadge status={data.status} />
              <ReviewBadge status={data.review_status} />
            </div>
          </div>
          <div className="card-body">
            <dl className="detail-list">
              <div>
                <dt>Reporter</dt>
                <dd>{data.reported_by.username}</dd>
              </div>
              <div>
                <dt>Observed</dt>
                <dd>{formatDateTime(data.observed_at)}</dd>
              </div>
              <div>
                <dt>Reported</dt>
                <dd>{formatDateTime(data.created_at)}</dd>
              </div>
              <div>
                <dt>Location</dt>
                <dd className="mono">{formatCoordinate(data.location)}</dd>
              </div>
              <div>
                <dt>GPS accuracy</dt>
                <dd>{formatAccuracy(data.location_accuracy_m)}</dd>
              </div>
              <div>
                <dt>Confirmed by</dt>
                <dd>
                  {data.confirmed_by
                    ? `User ${data.confirmed_by} · ${formatDateTime(data.confirmed_at)}`
                    : "Not confirmed"}
                </dd>
              </div>
              <div>
                <dt>Ticket</dt>
                <dd>
                  {data.ticket ? (
                    <Link to={`/tickets/${data.ticket.id}`}>
                      <TicketStatusBadge status={data.ticket.status} />{" "}
                      {data.ticket.ticket_number}
                    </Link>
                  ) : (
                    <span className="muted">None</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>AI suggestion</dt>
                <dd>
                  {data.ai.status === "ok" && data.ai.label
                    ? `${titleCase(data.ai.label)} · ${Math.round((data.ai.confidence ?? 0) * 100)}%`
                    : "Unavailable"}
                </dd>
              </div>
            </dl>
            {data.notes ? (
              <div className="detail-note">
                <strong>Notes</strong>
                <p>{data.notes}</p>
              </div>
            ) : null}
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Human decision</h2>
            <p className="card-subtitle">
              {canReview
                ? "Confirm the final condition label or reject unusable evidence."
                : data.review_status === "confirmed"
                  ? "This report is confirmed and visible according to its role rules."
                  : "This report is not awaiting your review."}
            </p>
          </div>
        </div>
        <div className="card-body stack">
          {canReview ? (
            <>
              <div className="form-grid two">
                <div className="form-field">
                  <label className="form-label" htmlFor="detail-final-status">
                    Final status
                  </label>
                  <select
                    className="select"
                    id="detail-final-status"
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
                  <label className="form-label" htmlFor="detail-confirm-notes">
                    Confirmation notes
                  </label>
                  <textarea
                    className="textarea"
                    id="detail-confirm-notes"
                    rows={3}
                    value={confirmNotes}
                    onChange={(event) => setConfirmNotes(event.target.value)}
                    maxLength={4000}
                  />
                </div>
              </div>
              {needsConfirmAnyway ? (
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={confirmAnyway}
                    onChange={(event) => setConfirmAnyway(event.target.checked)}
                  />
                  Confirm despite the low-confidence AI suggestion.
                </label>
              ) : null}
              <div className="form-field">
                <label className="form-label" htmlFor="reject-notes">
                  Rejection reason
                </label>
                <textarea
                  className="textarea"
                  id="reject-notes"
                  rows={2}
                  value={rejectNotes}
                  onChange={(event) => setRejectNotes(event.target.value)}
                  maxLength={4000}
                  placeholder="Optional reason for rejecting this report"
                />
              </div>
              <div className="form-actions">
                <button
                  className="button button-primary"
                  type="button"
                  onClick={() => {
                    void handleConfirm();
                  }}
                  disabled={busy || !finalStatus}
                >
                  {busy ? "Saving…" : "Confirm report"}
                </button>
                <button
                  className="button button-secondary"
                  type="button"
                  onClick={() => {
                    void handleReject();
                  }}
                  disabled={busy}
                >
                  Reject evidence
                </button>
              </div>
            </>
          ) : (
            <Alert tone={data.review_status === "confirmed" ? "success" : "info"}>
              {data.review_status === "confirmed"
                ? "This report has been human-confirmed."
                : "This report is rejected or no longer pending."}
            </Alert>
          )}
        </div>
      </section>
    </>
  );
}
