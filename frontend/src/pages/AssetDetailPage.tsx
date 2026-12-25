import { Link, useParams } from "react-router-dom";

import { AssetMap } from "../components/AssetMap";
import { HealthBadge, PriorityBadge, ReviewBadge, TicketStatusBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { MaintenanceForm } from "../components/MaintenanceForm";
import { PageHeader } from "../components/PageHeader";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  fetchAsset,
  fetchAssetHistory,
  fetchAssetMaintenance,
  fetchAssetTickets,
} from "../services/resources";
import type { AssetFeature } from "../types/api";
import {
  formatAccuracy,
  formatCoordinate,
  formatDateTime,
  formatRisk,
  titleCase,
} from "../utils/format";

export function AssetDetailPage() {
  const { assetId } = useParams();
  const id = Number(assetId);
  const { user } = useAuth();
  const canReport = user?.role !== "viewer";

  const { data, error, loading, reload } = useApiData(async () => {
    const [asset, history, tickets, maintenance] = await Promise.all([
      fetchAsset(id),
      fetchAssetHistory(id, { page_size: 20 }),
      fetchAssetTickets(id, { page_size: 20 }),
      fetchAssetMaintenance(id, { page_size: 20 }),
    ]);
    return { asset, history, tickets, maintenance };
  }, [id]);

  if (loading) {
    return <LoadingPanel label="Loading asset record" />;
  }

  if (error || !data) {
    return <ErrorState message={error ?? "This asset is unavailable."} onRetry={reload} />;
  }

  const { asset, history, tickets, maintenance } = data;
  const mapFeature: AssetFeature = {
    type: "Feature",
    geometry: {
      type: "Point",
      coordinates: [asset.location.longitude, asset.location.latitude],
    },
    properties: {
      asset_id: asset.id,
      asset_code: asset.asset_code,
      name: asset.name,
      asset_type: asset.asset_type_code,
      latest_status: asset.latest_status,
      latest_status_at: asset.latest_status_at,
      risk: asset.risk,
      open_ticket_id: asset.open_ticket_id,
      is_active: asset.is_active,
    },
  };

  return (
    <>
      <PageHeader
        title={asset.name}
        description={`${asset.asset_type_name} · ${asset.campus_name} · ${asset.asset_code}`}
        actions={
          <>
            <Link className="button button-secondary" to="/assets">
              Back to assets
            </Link>
            <Link className="button button-secondary" to="/map">
              View on map
            </Link>
            {canReport ? (
              <Link className="button button-primary" to={`/reports/new?asset=${asset.id}`}>
                New report
              </Link>
            ) : null}
          </>
        }
      />

      <div className="detail-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Asset record</h2>
              <p className="card-subtitle">Registry details and current field state.</p>
            </div>
            <HealthBadge status={asset.latest_status} />
          </div>
          <div className="card-body">
            <dl className="detail-list">
              <div>
                <dt>Asset code</dt>
                <dd className="mono">{asset.asset_code}</dd>
              </div>
              <div>
                <dt>Campus</dt>
                <dd>{asset.campus_name}</dd>
              </div>
              <div>
                <dt>Type</dt>
                <dd>{asset.asset_type_name}</dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <HealthBadge status={asset.latest_status} />
                  <span className="secondary-cell">
                    {asset.latest_status_at
                      ? formatDateTime(asset.latest_status_at)
                      : "No confirmed report yet"}
                  </span>
                </dd>
              </div>
              <div>
                <dt>Risk score</dt>
                <dd>{formatRisk(asset.risk)}</dd>
              </div>
              <div>
                <dt>Open ticket</dt>
                <dd>
                  {asset.open_ticket_id ? (
                    <Link to={`/tickets/${asset.open_ticket_id}`}>
                      #{asset.open_ticket_id}
                    </Link>
                  ) : (
                    <span className="muted">None</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>Coordinates</dt>
                <dd className="mono">{formatCoordinate(asset.location)}</dd>
              </div>
              <div>
                <dt>GPS accuracy</dt>
                <dd>{formatAccuracy(asset.location_accuracy_m)}</dd>
              </div>
              <div>
                <dt>Created by</dt>
                <dd>
                  {asset.created_by_username} · {formatDateTime(asset.created_at)}
                </dd>
              </div>
              <div>
                <dt>Active</dt>
                <dd>{asset.is_active ? "Yes" : "No"}</dd>
              </div>
            </dl>
            {asset.description ? (
              <div className="detail-note">
                <strong>Description</strong>
                <p>{asset.description}</p>
              </div>
            ) : null}
            {asset.notes ? (
              <div className="detail-note">
                <strong>Field notes</strong>
                <p>{asset.notes}</p>
              </div>
            ) : null}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Location</h2>
              <p className="card-subtitle">Registered coordinate, not a live GPS position.</p>
            </div>
          </div>
          <div className="card-body">
            <AssetMap
              center={asset.location}
              features={[mapFeature]}
              height="19rem"
              showPopups={false}
            />
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Confirmed history</h2>
            <p className="card-subtitle">Human-confirmed reports for this asset.</p>
          </div>
          <Link className="button button-ghost button-small" to={`/reports?asset=${asset.id}`}>
            Open reports
          </Link>
        </div>
        {history.items.length === 0 ? (
          <EmptyState
            mark="0"
            title="No confirmed reports"
            description="The first confirmed field report will appear here."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Observed</th>
                  <th>Status</th>
                  <th>Reporter</th>
                  <th>Photos</th>
                  <th>Review</th>
                  <th>Report</th>
                </tr>
              </thead>
              <tbody>
                {history.items.map((log) => (
                  <tr key={log.id}>
                    <td>{formatDateTime(log.observed_at)}</td>
                    <td>
                      <HealthBadge status={log.status} />
                    </td>
                    <td>{log.reported_by.username}</td>
                    <td>{log.photos.length}</td>
                    <td>
                      <ReviewBadge status={log.review_status} />
                    </td>
                    <td>
                      <Link to={`/reports/${log.id}`}>View report</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="detail-grid" style={{ marginTop: "1.25rem" }}>
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Tickets</h2>
              <p className="card-subtitle">Maintenance tickets linked to this asset.</p>
            </div>
          </div>
          {tickets.items.length === 0 ? (
            <EmptyState mark="0" title="No tickets" description="No ticket has been raised for this asset." />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ticket</th>
                    <th>Status</th>
                    <th>Priority</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {tickets.items.map((ticket) => (
                    <tr key={ticket.id}>
                      <td className="mono">
                        <Link to={`/tickets/${ticket.id}`}>
                          {ticket.ticket_number}
                        </Link>
                      </td>
                      <td>
                        <TicketStatusBadge status={ticket.status} />
                      </td>
                      <td>
                        <PriorityBadge priority={ticket.priority} />
                      </td>
                      <td>{formatDateTime(ticket.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Maintenance</h2>
              <p className="card-subtitle">Recorded work on this asset.</p>
            </div>
          </div>
          {canReport ? (
            <div
              className="card-body detail-note"
              style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}
            >
              <strong>Log maintenance</strong>
              <MaintenanceForm assetId={asset.id} onCreated={reload} />
            </div>
          ) : null}
          {maintenance.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No maintenance records"
              description="Completed maintenance will appear here."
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
                        <span className="primary-cell">{titleCase(record.activity_type)}</span>
                        {record.description ? (
                          <span className="secondary-cell">{record.description}</span>
                        ) : null}
                      </td>
                      <td>{record.performed_by_username ?? record.performed_by}</td>
                      <td>{formatDateTime(record.performed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
