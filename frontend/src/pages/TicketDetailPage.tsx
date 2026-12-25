import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Alert } from "../components/Alert";
import { PriorityBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { MaintenanceForm } from "../components/MaintenanceForm";
import { PageHeader } from "../components/PageHeader";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  acknowledgeTicket,
  assignTicket,
  closeTicket,
  commentTicket,
  fetchMaintenance,
  fetchTicket,
  fetchTicketTimeline,
  fetchUsers,
  resolveTicket,
  updateTicket,
} from "../services/resources";
import type {
  Page,
  TicketEvent,
  TicketPriority,
  TicketUpdateInput,
  User,
} from "../types/api";
import { getErrorMessage } from "../utils/errors";
import { formatDateTime, roleLabel, titleCase } from "../utils/format";

const priorityOptions: TicketPriority[] = ["low", "medium", "high", "critical"];
const activeStatuses = ["open", "acknowledged", "in_progress"];
const emptyUsers: Page<User> = {
  items: [],
  page: 1,
  page_size: 100,
  total: 0,
  pages: 0,
};

function toLocalInput(value: string | null): string {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function timelineLabel(event: TicketEvent): string {
  if (event.event_type === "created") {
    return "Ticket created";
  }
  if (event.event_type === "assigned") {
    return "Ticket assigned";
  }
  if (event.event_type === "comment") {
    return "Comment";
  }
  if (event.event_type === "status_changed") {
    return `${titleCase(event.from_status ?? "unknown")} → ${titleCase(event.to_status ?? "unknown")}`;
  }
  return titleCase(event.event_type);
}

export function TicketDetailPage() {
  const { ticketId } = useParams();
  const id = Number(ticketId);
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const { data, error, loading, reload } = useApiData(async () => {
    const [ticket, timeline, maintenance] = await Promise.all([
      fetchTicket(id),
      fetchTicketTimeline(id),
      fetchMaintenance({ ticket_id: id, page_size: 20 }),
    ]);
    return { ticket, timeline, maintenance };
  }, [id]);

  const usersData = useApiData(
    () =>
      isAdmin
        ? fetchUsers({ is_active: true, page_size: 100 })
        : Promise.resolve(emptyUsers),
    [isAdmin],
  );

  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [comment, setComment] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [priority, setPriority] = useState<TicketPriority>("medium");
  const [dueAt, setDueAt] = useState("");
  const [description, setDescription] = useState("");

  useEffect(() => {
    setResolutionNotes("");
    setComment("");
    setAssigneeId("");
    setActionError(null);
    setNotice(null);
  }, [id]);

  useEffect(() => {
    if (!data) {
      return;
    }
    setPriority(data.ticket.priority);
    setDueAt(toLocalInput(data.ticket.due_at));
    setDescription(data.ticket.description ?? "");
  }, [data]);

  if (loading) {
    return <LoadingPanel label="Loading ticket" />;
  }

  if (error || !data) {
    return (
      <ErrorState
        message={error ?? "This ticket is unavailable."}
        onRetry={reload}
      />
    );
  }

  const { ticket, timeline, maintenance } = data;
  const active = activeStatuses.includes(ticket.status);
  const terminal = ticket.status === "closed" || ticket.status === "cancelled";
  const canOperate = Boolean(
    user &&
      (isAdmin ||
        (user.role === "field_user" && ticket.assigned_to === user.id)),
  );
  const canCreateMaintenance = user?.role !== "viewer";
  const assignableUsers = usersData.data?.items ?? [];

  const perform = async (action: () => Promise<unknown>, message: string) => {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      await action();
      setNotice(message);
      reload();
    } catch (reason) {
      setActionError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  const handleAcknowledge = () => {
    void perform(() => acknowledgeTicket(ticket.id), "Ticket acknowledged.");
  };

  const handleResolve = () => {
    void perform(
      () => resolveTicket(ticket.id, resolutionNotes.trim() || undefined),
      "Ticket resolved.",
    );
  };

  const handleClose = () => {
    void perform(() => closeTicket(ticket.id), "Ticket closed.");
  };

  const handleComment = () => {
    if (!comment.trim()) {
      setActionError("Enter a comment before posting.");
      return;
    }
    void (async () => {
      setBusy(true);
      setActionError(null);
      setNotice(null);
      try {
        await commentTicket(ticket.id, comment.trim());
        setComment("");
        setNotice("Comment added to the ticket timeline.");
        reload();
      } catch (reason) {
        setActionError(getErrorMessage(reason));
      } finally {
        setBusy(false);
      }
    })();
  };

  const handleAssign = () => {
    if (!assigneeId) {
      setActionError("Choose an active user to assign.");
      return;
    }
    void perform(
      () => assignTicket(ticket.id, Number(assigneeId)),
      "Ticket assigned.",
    );
  };

  const handleSaveDetails = () => {
    const payload: TicketUpdateInput = {};
    if (priority !== ticket.priority) {
      payload.priority = priority;
    }
    if (description !== (ticket.description ?? "")) {
      payload.description = description;
    }
    const dueIso = dueAt ? new Date(dueAt).toISOString() : undefined;
    if (dueIso && dueIso !== ticket.due_at) {
      payload.due_at = dueIso;
    }
    if (Object.keys(payload).length === 0) {
      setNotice("No ticket detail changes to save.");
      return;
    }
    void perform(
      () => updateTicket(ticket.id, payload),
      "Ticket details saved.",
    );
  };

  return (
    <>
      <PageHeader
        title={ticket.ticket_number}
        description={`${ticket.asset_name ?? `Asset ${ticket.asset_id}`} · ${ticket.title}`}
        actions={
          <>
            <Link className="button button-secondary" to="/tickets">
              Back to tickets
            </Link>
            <Link
              className="button button-secondary"
              to={`/assets/${ticket.asset_id}`}
            >
              Open asset
            </Link>
            <Link
              className="button button-secondary"
              to={`/reports/${ticket.health_log_id}`}
            >
              Open report
            </Link>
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
              <h2 className="card-title">Ticket record</h2>
              <p className="card-subtitle">
                Lifecycle timestamps use database time.
              </p>
            </div>
            <div className="inline-badges">
              <TicketStatusBadge status={ticket.status} />
              <PriorityBadge priority={ticket.priority} />
            </div>
          </div>
          <div className="card-body">
            <dl className="detail-list">
              <div>
                <dt>Asset</dt>
                <dd>
                  <Link to={`/assets/${ticket.asset_id}`}>
                    {ticket.asset_name ?? `Asset ${ticket.asset_id}`}
                  </Link>
                  <span className="secondary-cell mono">
                    {ticket.asset_code ?? "—"}
                  </span>
                </dd>
              </div>
              <div>
                <dt>Report</dt>
                <dd>
                  <Link to={`/reports/${ticket.health_log_id}`}>
                    Report #{ticket.health_log_id}
                  </Link>
                </dd>
              </div>
              <div>
                <dt>Assignee</dt>
                <dd>
                  {ticket.assigned_to_username ?? (
                    <span className="muted">Unassigned</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>Created by</dt>
                <dd>User {ticket.created_by}</dd>
              </div>
              <div>
                <dt>Created</dt>
                <dd>{formatDateTime(ticket.created_at)}</dd>
              </div>
              <div>
                <dt>Due</dt>
                <dd>{formatDateTime(ticket.due_at)}</dd>
              </div>
              <div>
                <dt>Acknowledged</dt>
                <dd>{formatDateTime(ticket.acknowledged_at)}</dd>
              </div>
              <div>
                <dt>Resolved</dt>
                <dd>{formatDateTime(ticket.resolved_at)}</dd>
              </div>
              <div>
                <dt>Closed</dt>
                <dd>{formatDateTime(ticket.closed_at)}</dd>
              </div>
            </dl>
            {ticket.description ? (
              <div className="detail-note">
                <strong>Description</strong>
                <p>{ticket.description}</p>
              </div>
            ) : null}
            {ticket.resolution_notes ? (
              <div className="detail-note">
                <strong>Resolution notes</strong>
                <p>{ticket.resolution_notes}</p>
              </div>
            ) : null}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Actions</h2>
              <p className="card-subtitle">
                Only administrators or the assigned field user can operate this
                ticket.
              </p>
            </div>
          </div>
          <div className="card-body stack">
            {!canOperate ? (
              <Alert tone="info">
                Read-only view. An administrator must assign this ticket before
                lifecycle actions are available.
              </Alert>
            ) : null}

            {canOperate && active ? (
              <>
                {ticket.status === "open" ? (
                  <button
                    className="button button-primary"
                    type="button"
                    onClick={handleAcknowledge}
                    disabled={busy}
                  >
                    {busy ? "Saving…" : "Acknowledge ticket"}
                  </button>
                ) : null}
                <div className="form-field">
                  <label className="form-label" htmlFor="ticket-resolution-notes">
                    Resolution notes
                  </label>
                  <textarea
                    className="textarea"
                    id="ticket-resolution-notes"
                    rows={3}
                    value={resolutionNotes}
                    onChange={(event) => setResolutionNotes(event.target.value)}
                    maxLength={4000}
                    placeholder="What was done to resolve the issue?"
                  />
                </div>
                <button
                  className="button button-primary"
                  type="button"
                  onClick={handleResolve}
                  disabled={busy}
                >
                  {busy ? "Saving…" : "Resolve ticket"}
                </button>
              </>
            ) : null}

            {isAdmin && ticket.status === "resolved" ? (
              <button
                className="button button-secondary"
                type="button"
                onClick={handleClose}
                disabled={busy}
              >
                {busy ? "Saving…" : "Close ticket"}
              </button>
            ) : null}

            {canOperate ? (
              <div className="form-field">
                <label className="form-label" htmlFor="ticket-comment">
                  Add a timeline comment
                </label>
                <textarea
                  className="textarea"
                  id="ticket-comment"
                  rows={3}
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                  maxLength={4000}
                  placeholder="Add an update for the response team"
                />
                <div className="form-actions">
                  <button
                    className="button button-secondary"
                    type="button"
                    onClick={handleComment}
                    disabled={busy || !comment.trim()}
                  >
                    {busy ? "Saving…" : "Post comment"}
                  </button>
                </div>
              </div>
            ) : null}

            {isAdmin && !terminal ? (
              <>
                <div className="form-field">
                  <label className="form-label" htmlFor="ticket-assignee">
                    Assign to active user
                  </label>
                  <div className="inline-form">
                    <select
                      className="select"
                      id="ticket-assignee"
                      value={assigneeId}
                      onChange={(event) => setAssigneeId(event.target.value)}
                    >
                      <option value="">Choose a user</option>
                      {assignableUsers.map((assignable) => (
                        <option key={assignable.id} value={assignable.id}>
                          {assignable.username} ({roleLabel(assignable.role)})
                        </option>
                      ))}
                    </select>
                    <button
                      className="button button-secondary"
                      type="button"
                      onClick={handleAssign}
                      disabled={busy || !assigneeId}
                    >
                      Assign
                    </button>
                  </div>
                </div>

                <div className="form-grid two">
                  <div className="form-field">
                    <label className="form-label" htmlFor="ticket-priority">
                      Priority
                    </label>
                    <select
                      className="select"
                      id="ticket-priority"
                      value={priority}
                      onChange={(event) =>
                        setPriority(event.target.value as TicketPriority)
                      }
                    >
                      {priorityOptions.map((option) => (
                        <option key={option} value={option}>
                          {titleCase(option)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="form-field">
                    <label className="form-label" htmlFor="ticket-due-at">
                      Due at
                    </label>
                    <input
                      className="input"
                      id="ticket-due-at"
                      type="datetime-local"
                      value={dueAt}
                      onChange={(event) => setDueAt(event.target.value)}
                    />
                  </div>
                </div>
                <div className="form-field">
                  <label className="form-label" htmlFor="ticket-description">
                    Description
                  </label>
                  <textarea
                    className="textarea"
                    id="ticket-description"
                    rows={3}
                    value={description}
                    onChange={(event) => setDescription(event.target.value)}
                    maxLength={4000}
                  />
                </div>
                <div className="form-actions">
                  <button
                    className="button button-secondary"
                    type="button"
                    onClick={handleSaveDetails}
                    disabled={busy}
                  >
                    Save ticket details
                  </button>
                </div>
              </>
            ) : null}
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Timeline</h2>
            <p className="card-subtitle">
              Audit-visible ticket events in chronological order.
            </p>
          </div>
        </div>
        <div className="card-body">
          {timeline.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No timeline events"
              description="Lifecycle actions and comments will appear here."
            />
          ) : (
            <ol className="timeline">
              {timeline.items.map((event) => (
                <li className="timeline-item" key={event.id}>
                  <span className="timeline-dot" aria-hidden="true" />
                  <div>
                    <div className="timeline-title">
                      {timelineLabel(event)}
                    </div>
                    <div className="timeline-meta">
                      {event.actor_id ? `User ${event.actor_id}` : "System"} ·{" "}
                      {formatDateTime(event.created_at)}
                    </div>
                    {event.note ? (
                      <p className="timeline-note">{event.note}</p>
                    ) : null}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </div>
      </section>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Maintenance</h2>
            <p className="card-subtitle">
              Record work performed for this ticket and asset.
            </p>
          </div>
        </div>
        <div className="card-body stack">
          {canCreateMaintenance ? (
            <div className="detail-note" style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}>
              <strong>Log maintenance</strong>
              <MaintenanceForm
                assetId={ticket.asset_id}
                ticketId={ticket.id}
                onCreated={reload}
              />
            </div>
          ) : (
            <Alert tone="info">
              Viewers can read maintenance records but cannot create them.
            </Alert>
          )}

          {maintenance.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No maintenance records"
              description="Recorded work for this ticket will appear here."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Activity</th>
                    <th>Performed by</th>
                    <th>Performed</th>
                  </tr>
                </thead>
                <tbody>
                  {maintenance.items.map((record) => (
                    <tr key={record.id}>
                      <td>
                        <span className="primary-cell">
                          {titleCase(record.activity_type)}
                        </span>
                        {record.description ? (
                          <span className="secondary-cell">
                            {record.description}
                          </span>
                        ) : null}
                      </td>
                      <td>
                        {record.performed_by_username ??
                          record.performed_by}
                      </td>
                      <td>{formatDateTime(record.performed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
