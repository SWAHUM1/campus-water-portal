import { Navigate, Outlet } from "react-router-dom";

import { FullScreenLoader } from "../components/LoadingPanel";
import { useAuth } from "../hooks/useAuth";

export function GuestRoute() {
  const { status } = useAuth();

  if (status === "loading") {
    return <FullScreenLoader />;
  }

  if (status === "authenticated") {
    return <Navigate to="/" replace />;
  }

  return <Outlet />;
}
