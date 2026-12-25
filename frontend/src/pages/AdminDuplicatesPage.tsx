import { useState } from "react";

import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import {
  fetchDuplicates,
  reviewDuplicate,
  scanDuplicates,
} from "../services/resources";
import type {
  DuplicateCandidate,
  DuplicateKind,
  DuplicateStatus,
} from "../types/api";
import { formatDateTime, titleCase } from "../utils/format";

function candidateTitle(candidate: DuplicateCandidate): string {
  if (candidate.kind === "photo") {
    return `${candidate.photo_a?.asset_code ?? "Photo"} / ${candidate.photo_b?.asset_code ?? "Photo"}`;
  }
  return `${candidate.asset_a?.asset_code ?? "Asset"} / ${candidate.asset_b?.asset_code ?? "Asset"}`;
}

function statusTone(status: DuplicateStatus) {
  if (status === "confirmed") return "danger" as const;
  if (status === "dismissed") return "neutral" as const;
  return "warning" as const;
}

function Preview({ candidate }: { candidate: DuplicateCandidate }) {
  if (candidate.kind !== "photo") {
    return null;
  }
  const photos = [candidate.photo_a, candidate.photo_b];
  return (
    <div className="duplicate-previews">
      {photos.map((photo, index) =>
        photo ? (
          <figure key={photo.id} className="duplicate-preview">
            {photo.preview_url ? (
              <img src={photo.preview_url} alt={`Duplicate candidate ${index + 1}`} />
            ) : (
              <div className="photo-placeholder">Preview unavailable</div>
            )}
            <figcaption>
              {photo.asset_code} · photo #{photo.id}
            </figcaption>
          </figure>
        ) : null,
      )}
    </div>
  );
}

export function AdminDuplicatesPage() {
  const [status, setStatus] = useState<DuplicateStatus | "all">("pending");
  const [kind, setKind] = useState<DuplicateKind | "">("");
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [scanning, setScanning] = useState(false);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchDuplicates({
        page,
        page_size: 20,
        status,
        kind: kind || undefined,
      }),
    [page, status, kind],
  );

  const handleScan = async () => {
    setScanning(true);
    setMessage(null);
    try {
      const result = await scanDuplicates();
      setMessage(
        `Scanned ${result.scanned_photos} photos and ${result.scanned_assets} assets. ` +
          `Found ${result.new_photo_candidates} new photo and ` +
          `${result.new_asset_candidates} new asset candidates.`,
      );
      setPage(1);
      reload();
    } catch {
      setMessage("Duplicate scan failed. Try again or check the server logs.");
    } finally {
      setScanning(false);
    }
  };

  const handleReview = async (
    candidate: DuplicateCandidate,
    nextStatus: "confirmed" | "dismissed",
  ) => {
    setBusyId(candidate.id);
    setMessage(null);
    try {
      await reviewDuplicate(candidate.id, nextStatus);
      setMessage(
        `${nextStatus === "confirmed" ? "Confirmed" : "Dismissed"} candidate #${candidate.id}.`,
      );
      reload();
    } catch {
      setMessage("Review failed. The candidate may already have been reviewed.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Duplicate review"
        description="Admin-only review of perceptual-hash photo matches and nearby asset records. Nothing is merged or deleted automatically."
        actions={
          <button
            className="button button-primary"
            type="button"
            onClick={handleScan}
            disabled={scanning}
          >
            {scanning ? "Scanning…" : "Run scan"}
          </button>
        }
      />

      <form className="filter-bar" onSubmit={(event) => event.preventDefault()}>
        <div className="form-field" style={{ maxWidth: "14rem" }}>
          <label className="form-label" htmlFor="duplicate-status">
            Review state
          </label>
          <select
            className="select"
            id="duplicate-status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as DuplicateStatus | "all");
              setPage(1);
            }}
          >
            <option value="pending">Pending</option>
            <option value="confirmed">Confirmed</option>
            <option value="dismissed">Dismissed</option>
            <option value="all">All</option>
          </select>
        </div>
        <div className="form-field" style={{ maxWidth: "14rem" }}>
          <label className="form-label" htmlFor="duplicate-kind">
            Candidate type
          </label>
          <select
            className="select"
            id="duplicate-kind"
            value={kind}
            onChange={(event) => {
              setKind(event.target.value as DuplicateKind | "");
              setPage(1);
            }}
          >
            <option value="">All types</option>
            <option value="photo">Photo</option>
            <option value="asset">Asset</option>
          </select>
        </div>
      </form>

      {message ? <p className="inline-note">{message}</p> : null}
      {loading ? <LoadingPanel label="Loading duplicate candidates" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState
          message={error ?? "Duplicate candidates are unavailable."}
          onRetry={reload}
        />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Candidates</h2>
              <p className="card-subtitle">
                {data.total} candidate{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No duplicate candidates"
              description="Run a scan or switch the review-state filter."
            />
          ) : (
            <>
              <div className="duplicate-list">
                {data.items.map((candidate) => (
                  <article className="duplicate-card" key={candidate.id}>
                    <div className="duplicate-card-header">
                      <div>
                        <h3 className="duplicate-title">
                          {candidateTitle(candidate)}
                        </h3>
                        <p className="secondary-cell">
                          {titleCase(candidate.kind)} ·{" "}
                          {Math.round(candidate.similarity * 100)}% similar ·{" "}
                          {formatDateTime(candidate.created_at)}
                        </p>
                      </div>
                      <Badge tone={statusTone(candidate.status)}>
                        {titleCase(candidate.status)}
                      </Badge>
                    </div>

                    <Preview candidate={candidate} />

                    <dl className="duplicate-details">
                      {candidate.kind === "asset" ? (
                        <>
                          <div>
                            <dt>Asset A</dt>
                            <dd>
                              {candidate.asset_a
                                ? `${candidate.asset_a.asset_code} — ${candidate.asset_a.name}`
                                : "—"}
                            </dd>
                          </div>
                          <div>
                            <dt>Asset B</dt>
                            <dd>
                              {candidate.asset_b
                                ? `${candidate.asset_b.asset_code} — ${candidate.asset_b.name}`
                                : "—"}
                            </dd>
                          </div>
                        </>
                      ) : (
                        <>
                          <div>
                            <dt>Photo A</dt>
                            <dd>
                              {candidate.photo_a
                                ? `${candidate.photo_a.asset_code} · report #${candidate.photo_a.health_log_id}`
                                : "—"}
                            </dd>
                          </div>
                          <div>
                            <dt>Photo B</dt>
                            <dd>
                              {candidate.photo_b
                                ? `${candidate.photo_b.asset_code} · report #${candidate.photo_b.health_log_id}`
                                : "—"}
                            </dd>
                          </div>
                        </>
                      )}
                      <div>
                        <dt>Signal</dt>
                        <dd>
                          {candidate.details.hamming_distance !== undefined
                            ? `${candidate.details.hamming_distance} bit hash distance`
                            : candidate.details.asset_distance_m !== undefined
                              ? `${candidate.details.asset_distance_m} m apart`
                              : "—"}
                        </dd>
                      </div>
                    </dl>

                    {candidate.status === "pending" ? (
                      <div className="duplicate-actions">
                        <button
                          className="button button-secondary"
                          type="button"
                          onClick={() => handleReview(candidate, "dismissed")}
                          disabled={busyId === candidate.id}
                        >
                          Dismiss
                        </button>
                        <button
                          className="button button-danger"
                          type="button"
                          onClick={() => handleReview(candidate, "confirmed")}
                          disabled={busyId === candidate.id}
                        >
                          Confirm duplicate
                        </button>
                      </div>
                    ) : (
                      <p className="secondary-cell">
                        Reviewed {formatDateTime(candidate.reviewed_at)}
                        {candidate.reviewed_by
                          ? ` by user #${candidate.reviewed_by}`
                          : ""}
                      </p>
                    )}
                  </article>
                ))}
              </div>
              <Pagination
                page={data.page}
                pages={Math.max(1, Math.ceil(data.total / data.page_size))}
                total={data.total}
                onPageChange={setPage}
              />
            </>
          )}
        </section>
      ) : null}
    </>
  );
}
