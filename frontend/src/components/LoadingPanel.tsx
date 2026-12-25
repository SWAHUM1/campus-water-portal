import { Spinner } from "./Spinner";

export function LoadingPanel({ label = "Loading data" }: { label?: string }) {
  return (
    <div className="loading-panel" aria-live="polite">
      <Spinner large label={label} />
      <span>{label}</span>
    </div>
  );
}

export function FullScreenLoader({ label = "Checking your session" }: { label?: string }) {
  return (
    <div className="full-screen-state">
      <div className="loading-panel" aria-live="polite">
        <Spinner large label={label} />
        <span>{label}</span>
      </div>
    </div>
  );
}
