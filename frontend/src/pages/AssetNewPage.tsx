import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Alert } from "../components/Alert";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { LocationPicker } from "../components/LocationPicker";
import { PageHeader } from "../components/PageHeader";
import { useApiData } from "../hooks/useApiData";
import { useGeolocation } from "../hooks/useGeolocation";
import { createAsset, fetchAssetTypes, fetchCampuses } from "../services/resources";
import type { Coordinate } from "../utils/geo";
import { isNetworkError, getErrorMessage } from "../utils/errors";
import { formatAccuracy, formatCoordinate } from "../utils/format";

export function AssetNewPage() {
  const navigate = useNavigate();
  const geo = useGeolocation();
  const [assetCode, setAssetCode] = useState("");
  const [name, setName] = useState("");
  const [assetTypeId, setAssetTypeId] = useState("");
  const [campusId, setCampusId] = useState("");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [point, setPoint] = useState<Coordinate | null>(null);
  const [center, setCenter] = useState<Coordinate | null>(null);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const { data, error: loadError, loading, reload } = useApiData(async () => {
    const [campuses, assetTypes] = await Promise.all([
      fetchCampuses(),
      fetchAssetTypes(),
    ]);
    return {
      campuses: campuses.items.filter((campus) => campus.is_active),
      assetTypes: assetTypes.items.filter((type) => type.is_active),
    };
  }, []);

  useEffect(() => {
    if (!data) return;
    const campus = data.campuses.find((item) => String(item.id) === campusId);
    if (campus?.center) {
      setCenter(campus.center);
    }
  }, [campusId, data]);

  const handleLocate = async () => {
    const position = await geo.request();
    if (!position) return;
    setPoint({ latitude: position.latitude, longitude: position.longitude });
    setCenter({ latitude: position.latitude, longitude: position.longitude });
    setAccuracy(position.accuracy);
  };

  const handleMapPick = (value: Coordinate) => {
    setPoint(value);
    setAccuracy(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (!point) {
      setError("Choose the asset location on the map or use your current location.");
      return;
    }
    if (!assetTypeId || !campusId) {
      setError("Select an asset type and campus.");
      return;
    }
    setSubmitting(true);
    try {
      const asset = await createAsset({
        asset_code: assetCode.trim(),
        name: name.trim(),
        asset_type_id: Number(assetTypeId),
        campus_id: Number(campusId),
        description: description.trim() || null,
        notes: notes.trim() || null,
        latitude: point.latitude,
        longitude: point.longitude,
        location_accuracy_m: accuracy,
      });
      navigate(`/assets/${asset.id}`);
    } catch (reason) {
      setError(
        isNetworkError(reason)
          ? "The server could not be reached. Check your connection and try again."
          : getErrorMessage(reason),
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <LoadingPanel label="Loading asset reference data" />;
  }

  if (loadError || !data) {
    return <ErrorState message={loadError ?? "Asset reference data is unavailable."} onRetry={reload} />;
  }

  return (
    <>
      <PageHeader
        title="Register a water asset"
        description="Place the asset on the map, record a GPS accuracy, and add it to the campus register."
        actions={
          <Link className="button button-secondary" to="/assets">
            Back to assets
          </Link>
        }
      />

      {data.campuses.length === 0 || data.assetTypes.length === 0 ? (
        <Alert tone="warning" title="Reference data is incomplete">
          An admin must create an active campus and asset type before assets can be registered.
        </Alert>
      ) : null}

      {error ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alert tone="error">{error}</Alert>
        </div>
      ) : null}

      <form className="form detail-grid" onSubmit={handleSubmit}>
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Asset details</h2>
              <p className="card-subtitle">Codes are unique within the register.</p>
            </div>
          </div>
          <div className="card-body form">
            <div className="form-grid two">
              <div className="form-field">
                <label className="form-label" htmlFor="asset-code">
                  Asset code
                </label>
                <input
                  className="input"
                  id="asset-code"
                  value={assetCode}
                  onChange={(event) => setAssetCode(event.target.value)}
                  placeholder="DRAIN-N-001"
                  maxLength={40}
                  required
                />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="asset-name">
                  Name
                </label>
                <input
                  className="input"
                  id="asset-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="North library drain"
                  maxLength={160}
                  required
                />
              </div>
            </div>

            <div className="form-grid two">
              <div className="form-field">
                <label className="form-label" htmlFor="asset-type">
                  Asset type
                </label>
                <select
                  className="select"
                  id="asset-type"
                  value={assetTypeId}
                  onChange={(event) => setAssetTypeId(event.target.value)}
                  required
                >
                  <option value="">Select a type</option>
                  {data.assetTypes.map((type) => (
                    <option key={type.id} value={type.id}>
                      {type.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="asset-campus">
                  Campus
                </label>
                <select
                  className="select"
                  id="asset-campus"
                  value={campusId}
                  onChange={(event) => setCampusId(event.target.value)}
                  required
                >
                  <option value="">Select a campus</option>
                  {data.campuses.map((campus) => (
                    <option key={campus.id} value={campus.id}>
                      {campus.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="asset-description">
                Description
              </label>
              <textarea
                className="textarea"
                id="asset-description"
                rows={3}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                maxLength={4000}
              />
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="asset-notes">
                Field notes
              </label>
              <textarea
                className="textarea"
                id="asset-notes"
                rows={3}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                maxLength={4000}
              />
            </div>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Location</h2>
              <p className="card-subtitle">
                Click the map to place the asset. GPS accuracy is recorded only when you use
                your current location.
              </p>
            </div>
            <button
              className="button button-secondary button-small"
              type="button"
              onClick={() => {
                void handleLocate();
              }}
              disabled={geo.status === "locating"}
            >
              {geo.status === "locating" ? "Locating…" : "Use my location"}
            </button>
          </div>
          <div className="card-body stack">
            {geo.error ? <Alert tone="warning">{geo.error}</Alert> : null}
            <div className="location-summary">
              <span>
                <strong>Coordinates</strong>
                {formatCoordinate(point)}
              </span>
              <span>
                <strong>GPS accuracy</strong>
                {formatAccuracy(accuracy)}
              </span>
            </div>
            {center ? (
              <LocationPicker center={center} value={point} onPick={handleMapPick} />
            ) : (
              <EmptyState
                mark="⌖"
                title="Choose a map centre"
                description="Use your current location or select a campus with a configured map centre."
              />
            )}
            <button className="button button-primary" type="submit" disabled={submitting}>
              {submitting ? "Registering…" : "Register asset"}
            </button>
          </div>
        </section>
      </form>
    </>
  );
}
