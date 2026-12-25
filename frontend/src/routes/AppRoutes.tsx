import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";

import { FullScreenLoader } from "../components/LoadingPanel";
import { AppLayout } from "../layouts/AppLayout";
import { AuthLayout } from "../layouts/AuthLayout";
import { AdminCampusesPage } from "../pages/AdminCampusesPage";
import { AdminDuplicatesPage } from "../pages/AdminDuplicatesPage";
import { AdminUsersPage } from "../pages/AdminUsersPage";
import { AssetsPage } from "../pages/AssetsPage";
import { AuditLogPage } from "../pages/AuditLogPage";
import { DashboardPage } from "../pages/DashboardPage";
import { LoginPage } from "../pages/LoginPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { NotificationsPage } from "../pages/NotificationsPage";
import { RegisterPage } from "../pages/RegisterPage";
import { ReportDetailPage } from "../pages/ReportDetailPage";
import { ReportNewPage } from "../pages/ReportNewPage";
import { ReportsPage } from "../pages/ReportsPage";
import { TicketsPage } from "../pages/TicketsPage";
import { GuestRoute } from "./GuestRoute";
import { ProtectedRoute } from "./ProtectedRoute";
import { RoleRoute } from "./RoleRoute";

const AssetDetailPage = lazy(() =>
  import("../pages/AssetDetailPage").then((module) => ({
    default: module.AssetDetailPage,
  })),
);
const AssetNewPage = lazy(() =>
  import("../pages/AssetNewPage").then((module) => ({
    default: module.AssetNewPage,
  })),
);
const MapPage = lazy(() =>
  import("../pages/MapPage").then((module) => ({ default: module.MapPage })),
);
const AnalyticsPage = lazy(() =>
  import("../pages/AnalyticsPage").then((module) => ({
    default: module.AnalyticsPage,
  })),
);
const TicketDetailPage = lazy(() =>
  import("../pages/TicketDetailPage").then((module) => ({
    default: module.TicketDetailPage,
  })),
);

export function AppRoutes() {
  return (
    <Suspense fallback={<FullScreenLoader label="Loading page" />}>
      <Routes>
        <Route element={<GuestRoute />}>
          <Route element={<AuthLayout />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>
        </Route>

        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="assets" element={<AssetsPage />} />
            <Route path="assets/:assetId" element={<AssetDetailPage />} />
            <Route path="map" element={<MapPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="reports/:reportId" element={<ReportDetailPage />} />
            <Route path="tickets" element={<TicketsPage />} />
            <Route path="tickets/:ticketId" element={<TicketDetailPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="notifications" element={<NotificationsPage />} />

            <Route element={<RoleRoute roles={["admin", "field_user"]} />}>
              <Route path="assets/new" element={<AssetNewPage />} />
              <Route path="reports/new" element={<ReportNewPage />} />
            </Route>

            <Route element={<RoleRoute roles={["admin"]} />}>
              <Route path="admin/campuses" element={<AdminCampusesPage />} />
              <Route path="admin/duplicates" element={<AdminDuplicatesPage />} />
              <Route path="admin/users" element={<AdminUsersPage />} />
              <Route path="admin/audit" element={<AuditLogPage />} />
            </Route>

            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}
