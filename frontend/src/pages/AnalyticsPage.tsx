import {
  ArcElement,
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from "chart.js";
import { useState } from "react";
import { Doughnut, Line } from "react-chartjs-2";

import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import {
  downloadAnalyticsExport,
  fetchAnalyticsSummary,
  fetchCampuses,
  fetchClassDistribution,
  fetchCoverage,
  fetchLoggingSpeed,
  fetchResponseTimes,
  fetchRiskRanking,
  fetchTrends,
} from "../services/resources";
import type { HealthStatus } from "../types/api";
import { formatDate, formatDuration, formatRisk, titleCase } from "../utils/format";

ChartJS.register(
  ArcElement,
  BarElement,
  CategoryScale,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
);

const classColors: Record<HealthStatus, string> = {
  blocked: "#b42318",
  clear: "#027a48",
  overflow: "#6941c6",
  partial: "#b54708",
};

const classOrder: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];

function percent(value: number | null): string {
  return value === null ? "Not configured" : `${Math.round(value * 100)}%`;
}

export function AnalyticsPage() {
  const { user } = useAuth();
  const [campusId, setCampusId] = useState("");
  const [days, setDays] = useState(30);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const params = {
    campus_id: campusId ? Number(campusId) : undefined,
    days,
  };

  const { data, error, loading, reload } = useApiData(
    async () => {
      const [summary, coverage, trends, distribution, responseTimes, speed, risk, campuses] =
        await Promise.all([
          fetchAnalyticsSummary(params),
          fetchCoverage({ campus_id: params.campus_id }),
          fetchTrends(params),
          fetchClassDistribution(params),
          fetchResponseTimes(params),
          fetchLoggingSpeed(params),
          fetchRiskRanking({
            campus_id: params.campus_id,
            limit: 10,
          }),
          fetchCampuses(),
        ]);
      return { summary, coverage, trends, distribution, responseTimes, speed, risk, campuses };
    },
    [campusId, days],
  );

  const handleExport = async (format: "csv" | "json") => {
    if (!data) {
      return;
    }
    setExportError(null);
    setExporting(format);
    try {
      const { blob, filename } = await downloadAnalyticsExport({
        dataset: "health_logs",
        format,
        campus_id: params.campus_id,
        from: `${data.summary.from_date}T00:00:00Z`,
        to: `${data.summary.to_date}T23:59:59Z`,
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setExportError("The export could not be generated. Try a smaller date range.");
    } finally {
      setExporting(null);
    }
  };

  if (loading) {
    return <LoadingPanel label="Loading analytics" />;
  }

  if (error || !data) {
    return <ErrorState message={error ?? "Analytics are unavailable."} onRetry={reload} />;
  }

  const distributionByStatus = new Map(
    data.distribution.items.map((item) => [item.status, item.count]),
  );
  const trendLabels = data.trends.items.map((item) => formatDate(item.period));
  const trendData = {
    labels: trendLabels,
    datasets: [
      {
        label: "Confirmed logs",
        data: data.trends.items.map((item) => item.logs),
        borderColor: "#0f766e",
        backgroundColor: "rgb(15 118 110 / 0.16)",
        fill: true,
        tension: 0.35,
      },
      {
        label: "Tickets",
        data: data.trends.items.map((item) => item.tickets),
        borderColor: "#b54708",
        backgroundColor: "rgb(181 71 8 / 0.12)",
        fill: true,
        tension: 0.35,
      },
    ],
  };
  const classData = {
    labels: classOrder.map((status) => titleCase(status)),
    datasets: [
      {
        data: classOrder.map((status) => distributionByStatus.get(status) ?? 0),
        backgroundColor: classOrder.map((status) => classColors[status]),
        borderWidth: 0,
      },
    ],
  };

  return (
    <>
      <PageHeader
        title="Analytics"
        description="Operational coverage, reporting trends, response times, and the current risk ranking. Missing denominators stay visibly unconfigured."
        actions={
          user?.role === "admin" ? (
            <>
              <button
                className="button button-secondary"
                type="button"
                onClick={() => handleExport("csv")}
                disabled={exporting !== null}
              >
                {exporting === "csv" ? "Exporting…" : "Export CSV"}
              </button>
              <button
                className="button button-secondary"
                type="button"
                onClick={() => handleExport("json")}
                disabled={exporting !== null}
              >
                {exporting === "json" ? "Exporting…" : "Export JSON"}
              </button>
            </>
          ) : undefined
        }
      />

      <div className="filter-bar">
        <div className="form-field" style={{ maxWidth: "16rem" }}>
          <label className="form-label" htmlFor="analytics-campus">
            Campus
          </label>
          <select
            className="select"
            id="analytics-campus"
            value={campusId}
            onChange={(event) => setCampusId(event.target.value)}
          >
            <option value="">All campuses</option>
            {data.campuses.items.map((campus) => (
              <option key={campus.id} value={campus.id}>
                {campus.name}
              </option>
            ))}
          </select>
        </div>
        <div className="form-field" style={{ maxWidth: "12rem" }}>
          <label className="form-label" htmlFor="analytics-days">
            Window
          </label>
          <select
            className="select"
            id="analytics-days"
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
            <option value={365}>Last 365 days</option>
          </select>
        </div>
      </div>

      {exportError ? <div className="alert alert-error">{exportError}</div> : null}

      <div className="stats-grid">
        <StatCard
          label="Logging coverage"
          value={percent(data.coverage.coverage)}
          hint={
            data.coverage.configuration_required
              ? "Set a campus denominator in campus settings"
              : `${data.coverage.logged_assets} logged of ${data.coverage.total_known_assets ?? 0} known`
          }
        />
        <StatCard
          label="Active assets"
          value={data.summary.active_assets}
          hint={`${data.summary.assets_logged} logged in this window`}
        />
        <StatCard
          label="Confirmed logs"
          value={data.summary.confirmed_logs}
          hint={`${data.summary.problem_logs} blocked or overflow`}
        />
        <StatCard
          label="Pending review"
          value={data.summary.pending_logs}
          hint="Awaiting a human decision"
        />
        <StatCard
          label="Mean acknowledgement"
          value={formatDuration(data.responseTimes.mean_acknowledge_seconds)}
          hint={`${data.responseTimes.acknowledged_tickets} acknowledged tickets`}
        />
        <StatCard
          label="Mean resolution"
          value={formatDuration(data.responseTimes.mean_resolve_seconds)}
          hint={`${data.responseTimes.resolved_tickets} resolved tickets`}
        />
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Reporting trend</h2>
              <p className="card-subtitle">
                Confirmed logs and created tickets from {formatDate(data.trends.from_date)}.
              </p>
            </div>
          </div>
          <div className="card-body">
            <div className="chart-frame">
              <Line
                data={trendData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  interaction: { intersect: false, mode: "index" },
                  plugins: { legend: { position: "bottom" } },
                  scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
                }}
              />
            </div>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Confirmed labels</h2>
              <p className="card-subtitle">
                {data.distribution.total} confirmed log
                {data.distribution.total === 1 ? "" : "s"} in the window.
              </p>
            </div>
          </div>
          <div className="card-body">
            {data.distribution.total === 0 ? (
              <EmptyState
                mark="0"
                title="No confirmed labels"
                description="Class distribution appears after reports are confirmed."
              />
            ) : (
              <div className="chart-frame chart-frame-doughnut">
                <Doughnut
                  data={classData}
                  options={{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { position: "bottom" } },
                  }}
                />
              </div>
            )}
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Coverage by campus</h2>
            <p className="card-subtitle">
              Coverage uses the administrator-configured denominator. No denominator means no
              percentage.
            </p>
          </div>
        </div>
        {data.coverage.items.length === 0 ? (
          <EmptyState
            mark="0"
            title="No campuses configured"
            description="Add a campus before coverage can be measured."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Campus</th>
                  <th>Known assets</th>
                  <th>Registered</th>
                  <th>Logged</th>
                  <th>Coverage</th>
                </tr>
              </thead>
              <tbody>
                {data.coverage.items.map((item) => (
                  <tr key={item.campus_id}>
                    <td>
                      <span className="primary-cell">{item.campus_name}</span>
                      <span className="secondary-cell mono">{item.campus_code}</span>
                    </td>
                    <td>{item.total_known_assets ?? "Not configured"}</td>
                    <td>{item.registered_assets}</td>
                    <td>{item.logged_assets}</td>
                    <td>
                      {item.configuration_required ? (
                        <Badge tone="warning">Configuration required</Badge>
                      ) : (
                        percent(item.coverage)
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="dashboard-grid" style={{ marginTop: "1.25rem" }}>
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Logging speed</h2>
              <p className="card-subtitle">
                Time from field observation to upload, plus AI suggestion acceptance.
              </p>
            </div>
          </div>
          <div className="card-body stack">
            <div className="stats-grid" style={{ marginBottom: 0 }}>
              <StatCard
                label="Mean upload delay"
                value={formatDuration(data.speed.mean_observation_to_upload_seconds)}
                hint="Observation to saved draft"
              />
              <StatCard
                label="AI acceptance"
                value={percent(data.speed.ai_acceptance_rate)}
                hint={`${data.speed.ai_accepted_logs} of ${data.speed.ai_suggested_logs} suggestions`}
              />
            </div>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Risk ranking</h2>
              <p className="card-subtitle">
                Latest stored score per asset. {data.risk.model_version ?? "No model run yet"}.
              </p>
            </div>
          </div>
          <div className="card-body">
            {data.risk.items.length === 0 ? (
              <EmptyState
                mark="0"
                title="No risk scores"
                description="An administrator can run risk scoring to populate this ranking."
              />
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Asset</th>
                      <th>Risk</th>
                      <th>Band</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.risk.items.map((item) => (
                      <tr key={item.asset_id}>
                        <td>
                          <span className="primary-cell">{item.asset_name}</span>
                          <span className="secondary-cell mono">{item.asset_code}</span>
                        </td>
                        <td>{formatRisk(item.risk)}</td>
                        <td>
                          <Badge
                            tone={
                              item.risk_band === "high"
                                ? "danger"
                                : item.risk_band === "medium"
                                  ? "warning"
                                  : "success"
                            }
                          >
                            {titleCase(item.risk_band)}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
