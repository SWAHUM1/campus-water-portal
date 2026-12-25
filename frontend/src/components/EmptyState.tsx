import type { ReactNode } from "react";

interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
  mark?: string;
}

export function EmptyState({
  title,
  description,
  action,
  mark = "0",
}: EmptyStateProps) {
  return (
    <div className="empty-state">
      <div>
        <span className="empty-mark" aria-hidden="true">
          {mark}
        </span>
        <h3>{title}</h3>
        {description ? <p>{description}</p> : null}
        {action ? <div style={{ marginTop: "1rem" }}>{action}</div> : null}
      </div>
    </div>
  );
}
