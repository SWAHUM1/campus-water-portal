import { useState } from "react";

import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { useApiData } from "../hooks/useApiData";
import { fetchCampuses, updateCampus } from "../services/resources";
import type { Campus } from "../types/api";

function CoverageRow({
  campus,
  onSaved,
}: {
  campus: Campus;
  onSaved: () => void;
}) {
  const [value, setValue] = useState(
    campus.total_known_assets === null ? "" : String(campus.total_known_assets),
  );
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const parsed = value.trim() === "" ? null : Number(value);
      if (parsed !== null && (!Number.isInteger(parsed) || parsed <= 0)) {
        setError("Enter a positive whole number or leave blank.");
        return;
      }
      await updateCampus(campus.id, { total_known_assets: parsed });
      setMessage("Coverage denominator saved.");
      onSaved();
    } catch {
      setError("The campus could not be updated.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <tr>
      <td>
        <span className="primary-cell">{campus.name}</span>
        <span className="secondary-cell mono">{campus.code}</span>
      </td>
      <td>
        <Badge tone={campus.is_active ? "success" : "neutral"}>
          {campus.is_active ? "Active" : "Inactive"}
        </Badge>
      </td>
      <td>
        <div className="inline-form">
          <input
            className="input"
            inputMode="numeric"
            min={1}
            placeholder="Not configured"
            type="number"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            aria-label={`Known asset count for ${campus.name}`}
          />
          <button
            className="button button-secondary button-small"
            type="button"
            onClick={save}
            disabled={saving}
          >
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
        {message ? <span className="secondary-cell text-success">{message}</span> : null}
        {error ? <span className="secondary-cell text-danger">{error}</span> : null}
      </td>
      <td>
        {campus.total_known_assets === null ? (
          <Badge tone="warning">Configuration required</Badge>
        ) : (
          `${campus.total_known_assets} known assets`
        )}
      </td>
    </tr>
  );
}

export function AdminCampusesPage() {
  const { data, error, loading, reload } = useApiData(
    () => fetchCampuses(),
    [],
  );

  return (
    <>
      <PageHeader
        title="Campus coverage settings"
        description="Set the total known asset count per campus. Analytics reports coverage only when a denominator is configured."
      />

      {loading ? <LoadingPanel label="Loading campuses" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Campuses are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Coverage denominators</h2>
              <p className="card-subtitle">
                {data.total} campus{data.total === 1 ? "" : "es"} configured.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="0"
              title="No campuses"
              description="Create a campus before configuring coverage."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Campus</th>
                    <th>State</th>
                    <th>Known asset count</th>
                    <th>Current setting</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((campus) => (
                    <CoverageRow key={campus.id} campus={campus} onSaved={reload} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}
    </>
  );
}
