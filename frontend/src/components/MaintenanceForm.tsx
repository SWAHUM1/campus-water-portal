import { useState, type FormEvent } from "react";

import { Alert } from "./Alert";
import { createMaintenance } from "../services/resources";
import { getErrorMessage } from "../utils/errors";

interface MaintenanceFormProps {
  assetId: number;
  ticketId?: number;
  onCreated?: () => void;
}

const activitySuggestions = [
  "cleaning",
  "inspection",
  "repair",
  "desilting",
  "debris removal",
];

export function MaintenanceForm({
  assetId,
  ticketId,
  onCreated,
}: MaintenanceFormProps) {
  const fieldPrefix = ticketId ? `ticket-${ticketId}` : `asset-${assetId}`;
  const [activityType, setActivityType] = useState("");
  const [description, setDescription] = useState("");
  const [performedAt, setPerformedAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activityType.trim()) {
      setError("Enter the maintenance activity.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await createMaintenance({
        asset_id: assetId,
        ticket_id: ticketId,
        activity_type: activityType.trim(),
        description: description.trim() || undefined,
        performed_at: performedAt
          ? new Date(performedAt).toISOString()
          : undefined,
      });
      setActivityType("");
      setDescription("");
      setPerformedAt("");
      setNotice("Maintenance record saved.");
      onCreated?.();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="stack" onSubmit={handleSubmit}>
      {error ? <Alert tone="error">{error}</Alert> : null}
      {notice ? <Alert tone="success">{notice}</Alert> : null}
      <div className="form-grid two">
        <div className="form-field">
          <label className="form-label" htmlFor={`${fieldPrefix}-activity`}>
            Activity
          </label>
          <input
            className="input"
            id={`${fieldPrefix}-activity`}
            list={`${fieldPrefix}-activity-options`}
            value={activityType}
            onChange={(event) => setActivityType(event.target.value)}
            placeholder="Cleaning"
            maxLength={60}
            required
          />
          <datalist id={`${fieldPrefix}-activity-options`}>
            {activitySuggestions.map((activity) => (
              <option key={activity} value={activity} />
            ))}
          </datalist>
        </div>
        <div className="form-field">
          <label className="form-label" htmlFor={`${fieldPrefix}-performed-at`}>
            Performed at
          </label>
          <input
            className="input"
            id={`${fieldPrefix}-performed-at`}
            type="datetime-local"
            value={performedAt}
            onChange={(event) => setPerformedAt(event.target.value)}
          />
        </div>
      </div>
      <div className="form-field">
        <label className="form-label" htmlFor={`${fieldPrefix}-description`}>
          Work notes
        </label>
        <textarea
          className="textarea"
          id={`${fieldPrefix}-description`}
          rows={3}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          maxLength={4000}
          placeholder="What was cleared, repaired, or inspected?"
        />
      </div>
      <div className="form-actions">
        <button className="button button-primary" type="submit" disabled={busy}>
          {busy ? "Saving…" : "Save maintenance"}
        </button>
      </div>
    </form>
  );
}
