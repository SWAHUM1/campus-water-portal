import { useState } from "react";
import { Link } from "react-router-dom";

import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../services/resources";
import { formatDateTime, titleCase } from "../utils/format";

export function NotificationsPage() {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [working, setWorking] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchNotifications({
        page,
        page_size: 20,
        unread_only: unreadOnly || undefined,
      }),
    [page, unreadOnly],
  );

  const markOne = async (notificationId: number) => {
    setWorking(true);
    setActionError(null);
    try {
      await markNotificationRead(notificationId);
      reload();
    } catch {
      setActionError("The notification could not be marked as read.");
    } finally {
      setWorking(false);
    }
  };

  const markAll = async () => {
    setWorking(true);
    setActionError(null);
    try {
      await markAllNotificationsRead();
      reload();
    } catch {
      setActionError("Notifications could not be marked as read.");
    } finally {
      setWorking(false);
    }
  };

  const unreadCount = data?.items.filter((item) => item.read_at === null).length ?? 0;

  return (
    <>
      <PageHeader
        title="Notifications"
        description="Your in-app ticket alerts and delivery records. Email attempts are shown with their status and error."
        actions={
          <button
            className="button button-secondary"
            type="button"
            onClick={markAll}
            disabled={working || unreadCount === 0}
          >
            Mark all read
          </button>
        }
      />

      <div className="filter-bar">
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(event) => {
              setUnreadOnly(event.target.checked);
              setPage(1);
            }}
          />
          Show unread only
        </label>
      </div>

      {actionError ? <div className="alert alert-error">{actionError}</div> : null}
      {loading ? <LoadingPanel label="Loading notifications" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Notifications are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Notification center</h2>
              <p className="card-subtitle">
                {data.total} notification{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No notifications"
              description="Ticket alerts appear here after a blocked or overflow report is confirmed."
            />
          ) : (
            <>
              <div className="stack" style={{ padding: "var(--space-4) var(--space-5)" }}>
                {data.items.map((notification) => (
                  <article
                    key={notification.id}
                    className={
                      notification.read_at === null
                        ? "notification-row notification-unread"
                        : "notification-row"
                    }
                  >
                    <div>
                      <div className="notification-meta">
                        <Badge tone={notification.channel === "email" ? "info" : "neutral"}>
                          {titleCase(notification.channel)}
                        </Badge>
                        <Badge
                          tone={
                            notification.status === "sent"
                              ? "success"
                              : notification.status === "failed"
                                ? "danger"
                                : "warning"
                          }
                        >
                          {titleCase(notification.status)}
                        </Badge>
                        {notification.attempts > 0 ? (
                          <span className="muted">
                            {notification.attempts} attempt
                            {notification.attempts === 1 ? "" : "s"}
                          </span>
                        ) : null}
                      </div>
                      <h3 className="notification-title">{notification.title}</h3>
                      <p className="notification-body">{notification.body}</p>
                      {notification.error ? (
                        <p className="text-danger" style={{ fontSize: "0.78rem" }}>
                          {notification.error}
                        </p>
                      ) : null}
                      <div className="notification-meta">
                        <span className="muted">{formatDateTime(notification.created_at)}</span>
                        {notification.health_log_id ? (
                          <Link to={`/reports/${notification.health_log_id}`}>View report</Link>
                        ) : null}
                      </div>
                    </div>
                    {notification.read_at === null ? (
                      <button
                        className="button button-ghost button-small"
                        type="button"
                        onClick={() => markOne(notification.id)}
                        disabled={working}
                      >
                        Mark read
                      </button>
                    ) : (
                      <span className="muted" style={{ fontSize: "0.76rem" }}>
                        Read {formatDateTime(notification.read_at)}
                      </span>
                    )}
                  </article>
                ))}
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
