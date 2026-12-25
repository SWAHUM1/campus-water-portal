import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Alert } from "../components/Alert";
import { HealthBadge, ReviewBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { ReportDraftsPanel } from "../components/ReportDraftsPanel";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import { fetchHealthLogs } from "../services/resources";
import type { HealthStatus, ReviewStatus } from "../types/api";
import { formatDateTime, titleCase } from "../utils/format";

const statusOptions: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];
const reviewOptions: ReviewStatus[] = ["pending", "confirmed", "rejected"];

export function ReportsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const assetFilter = searchParams.get("asset");
  const assetId =
    assetFilter && Number.isFinite(Number(assetFilter))
      ? Number(assetFilter)
      : undefined;
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [reviewStatus, setReviewStatus] = useState(
    user?.role === "viewer" ? "confirmed" : "pending",
  );
  const [page, setPage] = useState(1);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchHealthLogs({
        page,
        page_size: 20,
        q: query || undefined,
        asset_id: assetId,
        status: status || undefined,
        review_status: reviewStatus || undefined,
      }),
    [page, query, status, reviewStatus, assetId],
  );

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setQuery(search.trim());
  };

  return (
    <>
      <PageHeader
        title="Field reports"
        description={
          user?.role === "viewer"
            ? "Confirmed health reports shared across the campus."
            : "Review submitted evidence, confirm the human label, and create maintenance tickets."
        }
        actions={
          user?.role !== "viewer" ? (
            <Link className="button button-primary" to="/reports/new">
              New report
            </Link>
          ) : null
        }
      />

      {assetId ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="info">
            Showing reports for asset #{assetId}.{" "}
            <Link to="/reports">Clear asset filter</Link>
          </Alert>
        </div>
      ) : null}

      <form className="filter-bar" onSubmit={handleSearch}>
        <div className="form-field">
          <label className="form-label" htmlFor="report-search">
            Search reports
          </label>
          <input
            className="input"
            id="report-search"
            placeholder="Asset name, code, or notes"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="form-field" style={{ maxWidth: "12rem" }}>
          <label className="form-label" htmlFor="report-status">
            Health status
          </label>
          <select
            className="select"
            id="report-status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Any status</option>
            {statusOptions.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </select>
        </div>
        <div className="form-field" style={{ maxWidth: "12rem" }}>
          <label className="form-label" htmlFor="report-review">
            Review state
          </label>
          <select
            className="select"
            id="report-review"
            value={reviewStatus}
            onChange={(event) => {
              setReviewStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Any review state</option>
            {reviewOptions.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </select>
        </div>
        <button className="button button-primary" type="submit">
          Apply filters
        </button>
        {query || status || reviewStatus !== (user?.role === "viewer" ? "confirmed" : "pending") ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => {
              setSearch("");
              setQuery("");
              setStatus("");
              setReviewStatus(user?.role === "viewer" ? "confirmed" : "pending");
              setPage(1);
            }}
          >
            Reset
          </button>
        ) : null}
      </form>

      {loading ? <LoadingPanel label="Loading reports" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Reports are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Report queue</h2>
              <p className="card-subtitle">
                {data.total} report{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No reports in this view"
              description="Change the filters, or wait for the next field submission to arrive."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Asset</th>
                      <th>Reported by</th>
                      <th>Status</th>
                      <th>Review</th>
                      <th>AI suggestion</th>
                      <th>Photos</th>
                      <th>Ticket</th>
                      <th>Observed</th>
                      <th>Report</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((log) => (
                      <tr key={log.id}>
                        <td>
                          <Link className="primary-cell" to={`/assets/${log.asset_id}`}>
                            {log.asset_name ?? `Asset ${log.asset_id}`}
                          </Link>
                          <span className="secondary-cell mono">{log.asset_code ?? "—"}</span>
                        </td>
                        <td>{log.reported_by.username}</td>
                        <td>
                          <HealthBadge status={log.status} />
                        </td>
                        <td>
                          <ReviewBadge status={log.review_status} />
                        </td>
                        <td>
                          {log.ai.status === "ok" && log.ai.label ? (
                            <>
                              <span className="primary-cell">{titleCase(log.ai.label)}</span>
                              <span className="secondary-cell">
                                {Math.round((log.ai.confidence ?? 0) * 100)}% confidence
                              </span>
                            </>
                          ) : (
                            <span className="muted">Unavailable</span>
                          )}
                        </td>
                        <td>{log.photos.length}</td>
                        <td>
                          {log.ticket ? (
                            <TicketStatusBadge status={log.ticket.status} />
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>{formatDateTime(log.observed_at)}</td>
                        <td>
                          <Link to={`/reports/${log.id}`}>Open</Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                onPageChange={setPage}
              />
            </>
          )}
        </section>
      ) : null}

      {user?.role !== "viewer" ? (
        <div style={{ marginTop: "1.25rem" }}>
          <ReportDraftsPanel />
        </div>
      ) : null}
    </>
  );
}
