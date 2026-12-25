import { Alert } from "./Alert";

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="stack">
      <Alert tone="error" title="Could not load this data">
        {message}
      </Alert>
      {onRetry ? (
        <div>
          <button className="button button-secondary" type="button" onClick={onRetry}>
            Try again
          </button>
        </div>
      ) : null}
    </div>
  );
}
