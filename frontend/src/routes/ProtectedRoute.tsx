import { Navigate, Outlet, useLocation } from "react-router-dom";

import { FullScreenLoader } from "../components/LoadingPanel";
import { useAuth } from "../hooks/useAuth";

export function ProtectedRoute() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return <FullScreenLoader />;
  }

  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return <Outlet />;
}
