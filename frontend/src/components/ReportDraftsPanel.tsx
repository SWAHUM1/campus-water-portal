import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { deleteReportDraft, listReportDrafts, submitReportDraft } from "../services/drafts";
import type { ReportDraft } from "../services/drafts";
import { getErrorMessage } from "../utils/errors";
import { formatDateTime } from "../utils/format";
import { Alert } from "./Alert";
import { EmptyState } from "./EmptyState";
import { LoadingPanel } from "./LoadingPanel";

export function ReportDraftsPanel() {
  const navigate = useNavigate();
  const [drafts, setDrafts] = useState<ReportDraft[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDrafts(await listReportDrafts());
    } catch {
      setError("Saved drafts are unavailable in this browser.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleUpload = async (draft: ReportDraft) => {
    setBusyId(draft.id);
    setError(null);
    setNotice(null);
    try {
      const log = await submitReportDraft(draft);
      setNotice("Draft uploaded. Confirm the human label to finish the report.");
      await load();
      navigate(`/reports/${log.id}`);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (draft: ReportDraft) => {
    setBusyId(draft.id);
    setError(null);
    try {
      await deleteReportDraft(draft.id);
      await load();
    } catch {
      setError("The draft could not be deleted.");
    } finally {
      setBusyId(null);
    }
  };

  if (loading) {
    return <LoadingPanel label="Checking saved drafts" />;
  }

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">Saved drafts</h2>
          <p className="card-subtitle">
            Stored only in this browser until uploaded. Clear drafts after use on shared devices.
          </p>
        </div>
      </div>
      <div className="card-body stack">
        {error ? <Alert tone="error">{error}</Alert> : null}
        {notice ? <Alert tone="success">{notice}</Alert> : null}
        {drafts.length === 0 ? (
          <EmptyState
            mark="⌁"
            title="No saved drafts"
            description="Reports saved offline, or drafts saved before submitting, appear here."
          />
        ) : (
          <div className="draft-list">
            {drafts.map((draft) => (
              <div className="draft-row" key={draft.id}>
                <div>
                  <strong>{draft.assetLabel || `Asset ${draft.assetId ?? "—"}`}</strong>
                  <div className="muted draft-meta">
                    {draft.photos.length} photo{draft.photos.length === 1 ? "" : "s"} ·{" "}
                    {formatDateTime(draft.createdAt)}
                    {draft.queued ? (
                      <span className="badge badge-warning draft-badge">Queued</span>
                    ) : null}
                  </div>
                </div>
                <div className="draft-actions">
                  <button
                    className="button button-secondary button-small"
                    type="button"
                    onClick={() => navigate(`/reports/new?draft=${draft.id}`)}
                    disabled={busyId === draft.id}
                  >
                    Resume
                  </button>
                  <button
                    className="button button-primary button-small"
                    type="button"
                    onClick={() => {
                      void handleUpload(draft);
                    }}
                    disabled={busyId === draft.id || !navigator.onLine}
                  >
                    {busyId === draft.id ? "Uploading…" : "Upload now"}
                  </button>
                  <button
                    className="button button-ghost button-small"
                    type="button"
                    onClick={() => {
                      void handleDelete(draft);
                    }}
                    disabled={busyId === draft.id}
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
