import { useState, type FormEvent } from "react";

import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import { fetchAuditLogs } from "../services/resources";
import { formatDateTime } from "../utils/format";

function detailsSummary(details: Record<string, unknown> | null): string {
  if (!details) {
    return "—";
  }
  const keys = Object.keys(details);
  return keys.length > 0 ? keys.join(", ") : "—";
}

export function AuditLogPage() {
  const [action, setAction] = useState("");
  const [entityType, setEntityType] = useState("");
  const [appliedAction, setAppliedAction] = useState("");
  const [appliedEntityType, setAppliedEntityType] = useState("");
  const [page, setPage] = useState(1);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchAuditLogs({
        page,
        page_size: 25,
        action: appliedAction || undefined,
        entity_type: appliedEntityType || undefined,
      }),
    [page, appliedAction, appliedEntityType],
  );

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setAppliedAction(action.trim());
    setAppliedEntityType(entityType.trim());
  };

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Admin-only record of security-relevant and workflow actions. Passwords and raw tokens are never stored."
      />

      <form className="filter-bar" onSubmit={handleSearch}>
        <div className="form-field">
          <label className="form-label" htmlFor="audit-action">
            Action
          </label>
          <input
            className="input"
            id="audit-action"
            placeholder="For example, auth.login"
            value={action}
            onChange={(event) => setAction(event.target.value)}
          />
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor="audit-entity">
            Entity type
          </label>
          <input
            className="input"
            id="audit-entity"
            placeholder="For example, asset"
            value={entityType}
            onChange={(event) => setEntityType(event.target.value)}
          />
        </div>
        <button className="button button-primary" type="submit">
          Apply filters
        </button>
        {appliedAction || appliedEntityType ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => {
              setAction("");
              setEntityType("");
              setAppliedAction("");
              setAppliedEntityType("");
              setPage(1);
            }}
          >
            Clear
          </button>
        ) : null}
      </form>

      {loading ? <LoadingPanel label="Loading audit events" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Audit events are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Audit events</h2>
              <p className="card-subtitle">
                {data.total} event{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No audit events found"
              description="Adjust the action or entity filters to widen the search."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>When</th>
                      <th>Actor</th>
                      <th>Action</th>
                      <th>Entity</th>
                      <th>Request</th>
                      <th>Source</th>
                      <th>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((event) => (
                      <tr key={event.id}>
                        <td>{formatDateTime(event.created_at)}</td>
                        <td>
                          {event.actor_user_id ? (
                            <span className="mono">#{event.actor_user_id}</span>
                          ) : (
                            <span className="muted">System</span>
                          )}
                        </td>
                        <td>
                          <span className="primary-cell mono">{event.action}</span>
                        </td>
                        <td>
                          <span className="primary-cell">{event.entity_type}</span>
                          <span className="secondary-cell mono">{event.entity_id ?? "—"}</span>
                        </td>
                        <td>
                          <span className="mono" title={event.request_id ?? undefined}>
                            {event.request_id ? `${event.request_id.slice(0, 12)}…` : "—"}
                          </span>
                        </td>
                        <td>
                          <span className="secondary-cell">{event.ip_address ?? "—"}</span>
                          <span className="secondary-cell" title={event.user_agent ?? undefined}>
                            {event.user_agent ? `${event.user_agent.slice(0, 28)}…` : "—"}
                          </span>
                        </td>
                        <td>
                          <span title={event.details ? JSON.stringify(event.details) : undefined}>
                            {detailsSummary(event.details)}
                          </span>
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
    </>
  );
}
