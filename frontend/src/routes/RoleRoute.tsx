import { Navigate, Outlet } from "react-router-dom";

import { FullScreenLoader } from "../components/LoadingPanel";
import { useAuth } from "../hooks/useAuth";
import type { Role } from "../types/api";

export function RoleRoute({ roles }: { roles: Role[] }) {
  const { status, user } = useAuth();

  if (status === "loading") {
    return <FullScreenLoader />;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (!roles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }

  return <Outlet />;
}
