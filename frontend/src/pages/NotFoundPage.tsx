import { Link } from "react-router-dom";

import { EmptyState } from "../components/EmptyState";

export function NotFoundPage() {
  return (
    <EmptyState
      mark="404"
      title="Page not found"
      description="The page you requested does not exist or may have moved."
      action={
        <Link className="button button-primary" to="/">
          Back to dashboard
        </Link>
      }
    />
  );
}
