import { useState } from "react";
import { Link } from "react-router-dom";

import { PriorityBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import { fetchTickets } from "../services/resources";
import type { TicketPriority, TicketStatus } from "../types/api";
import { formatDateTime, titleCase } from "../utils/format";

const statusOptions: TicketStatus[] = [
  "open",
  "acknowledged",
  "in_progress",
  "resolved",
  "closed",
  "cancelled",
];
const priorityOptions: TicketPriority[] = ["low", "medium", "high", "critical"];

export function TicketsPage() {
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [page, setPage] = useState(1);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchTickets({
        page,
        page_size: 20,
        status: status || undefined,
        priority: priority || undefined,
      }),
    [page, status, priority],
  );

  return (
    <>
      <PageHeader
        title="Maintenance tickets"
        description="Confirmed blocked and overflow reports become tickets with an auditable lifecycle."
      />

      <div className="filter-bar">
        <div className="form-field" style={{ maxWidth: "13rem" }}>
          <label className="form-label" htmlFor="ticket-status">
            Status
          </label>
          <select
            className="select"
            id="ticket-status"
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
        <div className="form-field" style={{ maxWidth: "13rem" }}>
          <label className="form-label" htmlFor="ticket-priority">
            Priority
          </label>
          <select
            className="select"
            id="ticket-priority"
            value={priority}
            onChange={(event) => {
              setPriority(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Any priority</option>
            {priorityOptions.map((option) => (
              <option key={option} value={option}>
                {titleCase(option)}
              </option>
            ))}
          </select>
        </div>
        {status || priority ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => {
              setStatus("");
              setPriority("");
              setPage(1);
            }}
          >
            Clear filters
          </button>
        ) : null}
      </div>

      {loading ? <LoadingPanel label="Loading tickets" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Tickets are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Ticket queue</h2>
              <p className="card-subtitle">
                {data.total} ticket{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No tickets in this view"
              description="Tickets are created automatically when a blocked or overflow report is confirmed."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Ticket</th>
                      <th>Asset</th>
                      <th>Status</th>
                      <th>Priority</th>
                      <th>Assignee</th>
                      <th>Created</th>
                      <th>Due</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((ticket) => (
                      <tr key={ticket.id}>
                        <td>
                          <Link
                            className="primary-cell mono"
                            to={`/tickets/${ticket.id}`}
                          >
                            {ticket.ticket_number}
                          </Link>
                          <span className="secondary-cell">{ticket.title}</span>
                        </td>
                        <td>
                          <span className="primary-cell">
                            {ticket.asset_name ?? `Asset ${ticket.asset_id}`}
                          </span>
                          <span className="secondary-cell mono">{ticket.asset_code ?? "—"}</span>
                        </td>
                        <td>
                          <TicketStatusBadge status={ticket.status} />
                        </td>
                        <td>
                          <PriorityBadge priority={ticket.priority} />
                        </td>
                        <td>{ticket.assigned_to_username ?? <span className="muted">Unassigned</span>}</td>
                        <td>{formatDateTime(ticket.created_at)}</td>
                        <td>{formatDateTime(ticket.due_at)}</td>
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
