import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { HealthBadge } from "../components/Badges";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import { useAuth } from "../hooks/useAuth";
import { fetchAssets } from "../services/resources";
import type { HealthStatus } from "../types/api";
import { formatDateTime, formatRisk, titleCase } from "../utils/format";

const statusOptions: HealthStatus[] = ["clear", "partial", "blocked", "overflow"];

export function AssetsPage() {
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchAssets({
        page,
        page_size: 20,
        q: query || undefined,
        status: status || undefined,
      }),
    [page, query, status],
  );

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setQuery(search.trim());
  };

  return (
    <>
      <PageHeader
        title="Water assets"
        description="Drains, ponds, channels, and other water assets registered across campus."
        actions={
          user?.role !== "viewer" ? (
            <Link className="button button-primary" to="/assets/new">
              Register asset
            </Link>
          ) : null
        }
      />

      <form className="filter-bar" onSubmit={handleSearch}>
        <div className="form-field">
          <label className="form-label" htmlFor="asset-search">
            Search assets
          </label>
          <input
            className="input"
            id="asset-search"
            placeholder="Name, code, or campus"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="form-field" style={{ maxWidth: "13rem" }}>
          <label className="form-label" htmlFor="asset-status">
            Latest status
          </label>
          <select
            className="select"
            id="asset-status"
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
        <button className="button button-primary" type="submit">
          Apply filters
        </button>
        {query || status ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => {
              setSearch("");
              setQuery("");
              setStatus("");
              setPage(1);
            }}
          >
            Clear
          </button>
        ) : null}
      </form>

      {loading ? <LoadingPanel label="Loading assets" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Assets are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Asset register</h2>
              <p className="card-subtitle">
                {data.total} asset{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="⌕"
              title="No assets found"
              description="Try a different search or status filter, or register the first asset for this campus."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Asset</th>
                      <th>Type and campus</th>
                      <th>Latest status</th>
                      <th>Risk</th>
                      <th>Open ticket</th>
                      <th>Last update</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((asset) => (
                      <tr key={asset.id}>
                        <td>
                          <Link className="primary-cell" to={`/assets/${asset.id}`}>
                            {asset.name}
                          </Link>
                          <span className="secondary-cell mono">{asset.asset_code}</span>
                        </td>
                        <td>
                          <span className="primary-cell">{asset.asset_type_name}</span>
                          <span className="secondary-cell">{asset.campus_name}</span>
                        </td>
                        <td>
                          <HealthBadge status={asset.latest_status} />
                          {asset.latest_status_at ? (
                            <span className="secondary-cell">
                              {formatDateTime(asset.latest_status_at)}
                            </span>
                          ) : null}
                        </td>
                        <td>{formatRisk(asset.risk)}</td>
                        <td>
                          {asset.open_ticket_id ? (
                            <span className="mono">#{asset.open_ticket_id}</span>
                          ) : (
                            <span className="muted">None</span>
                          )}
                        </td>
                        <td>{formatDateTime(asset.updated_at)}</td>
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
