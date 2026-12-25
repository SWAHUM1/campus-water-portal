import { Link } from "react-router-dom";

import { HealthBadge, ReviewBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  fetchAssets,
  fetchHealthLogs,
  fetchMeta,
  fetchTickets,
  fetchUsers,
} from "../services/resources";
import type { HealthStatus } from "../types/api";
import { formatDateTime, formatRisk } from "../utils/format";

const attentionStatuses: HealthStatus[] = ["blocked", "overflow"];

export function DashboardPage() {
  const { user } = useAuth();
  const canReview = user?.role !== "viewer";
  const isAdmin = user?.role === "admin";

  const { data, error, loading, reload } = useApiData(
    async () => {
      const [assets, reviewLogs, tickets, recentLogs, meta] = await Promise.all([
        fetchAssets({ page_size: 100 }),
        fetchHealthLogs(
          canReview
            ? { review_status: "pending", page_size: 1 }
            : { review_status: "confirmed", page_size: 1 },
        ),
        fetchTickets({ status: "open", page_size: 1 }),
        fetchHealthLogs({ page_size: 5 }),
        fetchMeta(),
      ]);
      const accounts = isAdmin
        ? await Promise.all([
            fetchUsers({ page_size: 1 }),
            fetchUsers({ is_active: true, page_size: 1 }),
          ])
        : null;
      return { assets, reviewLogs, tickets, recentLogs, meta, accounts };
    },
    [user?.id, canReview, isAdmin],
  );

  if (loading) {
    return <LoadingPanel label="Loading your workspace" />;
  }

  if (error || !data) {
    return <ErrorState message={error ?? "Dashboard data is unavailable."} onRetry={reload} />;
  }

  const attention = data.assets.items
    .filter(
      (asset) =>
        (asset.latest_status && attentionStatuses.includes(asset.latest_status)) ||
        (asset.risk ?? 0) >= 0.5,
    )
    .slice(0, 5);

  return (
    <>
      <PageHeader
        title={`Welcome back, ${user?.username ?? "team"}`}
        description={
          canReview
            ? "Review the latest field evidence, clear pending reports, and keep open tickets moving."
            : "Track confirmed water asset conditions and the maintenance work they trigger."
        }
        actions={
          canReview ? (
            <>
              <Link className="button button-secondary" to="/map">
                Open map
              </Link>
              <Link className="button button-secondary" to="/reports">
                Review reports
              </Link>
              <Link className="button button-primary" to="/reports/new">
                New report
              </Link>
            </>
          ) : (
            <>
              <Link className="button button-secondary" to="/assets">
                Browse assets
              </Link>
              <Link className="button button-secondary" to="/map">
                Open map
              </Link>
            </>
          )
        }
      />

      <div className="stats-grid">
        <StatCard
          label="Assets on register"
          value={data.assets.total}
          hint="Across all campuses"
        />
        <StatCard
          label={canReview ? "Pending review" : "Confirmed logs"}
          value={data.reviewLogs.total}
          hint={canReview ? "Awaiting a human decision" : "Visible to your role"}
        />
        <StatCard
          label="Open tickets"
          value={data.tickets.total}
          hint="Confirmed issues needing action"
        />
        {data.accounts ? (
          <StatCard
            label="Active accounts"
            value={data.accounts[1].total}
            hint={`${data.accounts[0].total} accounts in total`}
          />
        ) : null}
        <StatCard
          label="AI classifier"
          value={data.meta.ai.photo_classifier.available ? "Online" : "Advisory only"}
          hint={
            data.meta.ai.photo_classifier.available
              ? "Every label still needs confirmation"
              : "No model is serving predictions yet"
          }
        />
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Assets needing attention</h2>
              <p className="card-subtitle">
                Blocked, overflow, or elevated-risk assets from the current register.
              </p>
            </div>
            <Link className="button button-ghost button-small" to="/assets">
              View all
            </Link>
          </div>
          <div className="card-body">
            {attention.length === 0 ? (
              <EmptyState
                mark="✓"
                title="No assets flagged"
                description="No asset currently has a blocked or overflow status, or a risk score above 50%."
              />
            ) : (
              <div className="stack">
                {attention.map((asset) => (
                  <div
                    key={asset.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "1rem",
                      paddingBottom: "0.85rem",
                      borderBottom: "1px solid var(--color-border)",
                    }}
                  >
                    <div>
                      <strong>{asset.name}</strong>
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        {asset.asset_code} · {asset.campus_name}
                      </div>
                    </div>
                    <div style={{ textAlign: "right" }}>
                      <HealthBadge status={asset.latest_status} />
                      <div className="muted" style={{ fontSize: "0.76rem", marginTop: "0.25rem" }}>
                        Risk {formatRisk(asset.risk)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Workspace status</h2>
              <p className="card-subtitle">Runtime configuration and feature availability.</p>
            </div>
          </div>
          <div className="card-body stack">
            <div>
              <div className="muted" style={{ fontSize: "0.75rem", fontWeight: 700 }}>
                ENVIRONMENT
              </div>
              <strong>{data.meta.environment}</strong>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                {data.meta.name} · API {data.meta.api_version}
              </div>
            </div>
            <div>
              <div className="muted" style={{ fontSize: "0.75rem", fontWeight: 700 }}>
                PHOTO STORAGE
              </div>
              <strong>{data.meta.storage.backend}</strong>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                {data.meta.storage.configured ? "Configured" : "Not configured"}
              </div>
            </div>
            <div>
              <div className="muted" style={{ fontSize: "0.75rem", fontWeight: 700 }}>
                RISK MODEL
              </div>
              <strong>{data.meta.ai.risk_model.available ? "Available" : "Rules only"}</strong>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                {data.meta.ai.mode}
              </div>
            </div>
            <div>
              <div className="muted" style={{ fontSize: "0.75rem", fontWeight: 700 }}>
                CONFIDENCE GATE
              </div>
              <strong>{Math.round(data.meta.ai.confidence_threshold * 100)}%</strong>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                Below this, review is required
              </div>
            </div>
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Latest reports</h2>
            <p className="card-subtitle">
              {canReview
                ? "The newest submissions visible to your role."
                : "Confirmed reports shared with viewers."}
            </p>
          </div>
          <Link className="button button-ghost button-small" to="/reports">
            Open reports
          </Link>
        </div>
        {data.recentLogs.items.length === 0 ? (
          <EmptyState
            mark="0"
            title="No reports yet"
            description="Field submissions will appear here once they are created."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Status</th>
                  <th>Review</th>
                  <th>Ticket</th>
                  <th>Observed</th>
                </tr>
              </thead>
              <tbody>
                {data.recentLogs.items.map((log) => (
                  <tr key={log.id}>
                    <td>
                      <Link className="primary-cell" to={`/reports/${log.id}`}>
                        {log.asset_name ?? `Asset ${log.asset_id}`}
                      </Link>
                      <span className="secondary-cell">{log.asset_code ?? "—"}</span>
                    </td>
                    <td>
                      <HealthBadge status={log.status} />
                    </td>
                    <td>
                      <ReviewBadge status={log.review_status} />
                    </td>
                    <td>
                      {log.ticket ? (
                        <TicketStatusBadge status={log.ticket.status} />
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td>{formatDateTime(log.observed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
