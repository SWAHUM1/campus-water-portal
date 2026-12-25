import type {
  AnalyticsSummary,
  Asset,
  AssetCreate,
  AssetGeoJSON,
  AssetType,
  AuditLog,
  Campus,
  ClassDistribution,
  Coverage,
  DuplicateCandidate,
  DuplicateKind,
  DuplicateListResponse,
  DuplicateScanResult,
  DuplicateStatus,
  HealthLog,
  LoggingSpeed,
  Maintenance,
  Meta,
  Notification,
  Page,
  ResponseTimes,
  RiskScore,
  RiskRankingResponse,
  MaintenanceCreateInput,
  Role,
  Ticket,
  TicketEvent,
  TicketTimeline,
  TicketUpdateInput,
  Trends,
  User,
} from "../types/api";
import { api, UPLOAD_BASE_URL } from "./api";

export interface PageParams {
  page?: number;
  page_size?: number;
}

export async function fetchMeta(): Promise<Meta> {
  const response = await api.get<Meta>("/meta");
  return response.data;
}

export async function fetchCampuses(): Promise<Page<Campus>> {
  const response = await api.get<Page<Campus>>("/campuses", {
    params: { page_size: 100 },
  });
  return response.data;
}

export async function fetchAssetTypes(): Promise<Page<AssetType>> {
  const response = await api.get<Page<AssetType>>("/asset-types", {
    params: { page_size: 100 },
  });
  return response.data;
}

export async function fetchAssets(
  params: PageParams & {
    q?: string;
    campus_id?: number;
    asset_type_id?: number;
    status?: string;
    is_active?: boolean;
  } = {},
): Promise<Page<Asset>> {
  const response = await api.get<Page<Asset>>("/assets", { params });
  return response.data;
}

export async function fetchHealthLogs(
  params: PageParams & {
    asset_id?: number;
    campus_id?: number;
    status?: string;
    review_status?: string;
    reported_by?: number;
    q?: string;
  } = {},
): Promise<Page<HealthLog>> {
  const response = await api.get<Page<HealthLog>>("/health-logs", { params });
  return response.data;
}

export async function fetchTickets(
  params: PageParams & {
    status?: string;
    priority?: string;
    assigned_to?: number;
    asset_id?: number;
    campus_id?: number;
  } = {},
): Promise<Page<Ticket>> {
  const response = await api.get<Page<Ticket>>("/tickets", { params });
  return response.data;
}

export async function fetchTicket(ticketId: number): Promise<Ticket> {
  const response = await api.get<Ticket>(`/tickets/${ticketId}`);
  return response.data;
}

export async function fetchTicketTimeline(
  ticketId: number,
): Promise<TicketTimeline> {
  const response = await api.get<TicketTimeline>(
    `/tickets/${ticketId}/timeline`,
  );
  return response.data;
}

export async function updateTicket(
  ticketId: number,
  payload: TicketUpdateInput,
): Promise<Ticket> {
  const response = await api.patch<Ticket>(`/tickets/${ticketId}`, payload);
  return response.data;
}

export async function acknowledgeTicket(ticketId: number): Promise<Ticket> {
  const response = await api.post<Ticket>(`/tickets/${ticketId}/acknowledge`);
  return response.data;
}

export async function assignTicket(
  ticketId: number,
  assignedTo: number,
): Promise<Ticket> {
  const response = await api.post<Ticket>(`/tickets/${ticketId}/assign`, {
    assigned_to: assignedTo,
  });
  return response.data;
}

export async function resolveTicket(
  ticketId: number,
  resolutionNotes?: string,
): Promise<Ticket> {
  const response = await api.post<Ticket>(`/tickets/${ticketId}/resolve`, {
    resolution_notes: resolutionNotes || null,
  });
  return response.data;
}

export async function closeTicket(ticketId: number): Promise<Ticket> {
  const response = await api.post<Ticket>(`/tickets/${ticketId}/close`);
  return response.data;
}

export async function commentTicket(
  ticketId: number,
  note: string,
): Promise<TicketEvent> {
  const response = await api.post<TicketEvent>(
    `/tickets/${ticketId}/comments`,
    { note },
  );
  return response.data;
}

export async function fetchUsers(
  params: PageParams & {
    q?: string;
    role?: string;
    is_active?: boolean;
  } = {},
): Promise<Page<User>> {
  const response = await api.get<Page<User>>("/users", { params });
  return response.data;
}

export interface UserUpdateInput {
  role?: Role;
  is_active?: boolean;
}

export async function updateUser(
  userId: number,
  input: UserUpdateInput,
): Promise<User> {
  const response = await api.patch<User>(`/users/${userId}`, input);
  return response.data;
}

export async function fetchAuditLogs(
  params: PageParams & {
    action?: string;
    entity_type?: string;
    actor_user_id?: number;
  } = {},
): Promise<Page<AuditLog>> {
  const response = await api.get<Page<AuditLog>>("/audit-logs", { params });
  return response.data;
}


export interface AssetQueryParams {
  q?: string;
  campus_id?: number;
  asset_type_id?: number;
  status?: string;
  is_active?: boolean;
  bbox?: string;
}

export async function fetchAsset(assetId: number): Promise<Asset> {
  const response = await api.get<Asset>(`/assets/${assetId}`);
  return response.data;
}

export async function fetchAssetGeoJSON(
  params: AssetQueryParams = {},
): Promise<AssetGeoJSON> {
  const response = await api.get<AssetGeoJSON>("/assets/geojson", { params });
  return response.data;
}

export async function createAsset(payload: AssetCreate): Promise<Asset> {
  const response = await api.post<Asset>("/assets", payload);
  return response.data;
}

export async function fetchAssetHistory(
  assetId: number,
  params: PageParams = {},
): Promise<Page<HealthLog>> {
  const response = await api.get<Page<HealthLog>>(
    `/assets/${assetId}/health-logs`,
    { params },
  );
  return response.data;
}

export async function fetchAssetTickets(
  assetId: number,
  params: PageParams = {},
): Promise<Page<Ticket>> {
  const response = await api.get<Page<Ticket>>(`/assets/${assetId}/tickets`, {
    params,
  });
  return response.data;
}

export async function fetchAssetMaintenance(
  assetId: number,
  params: PageParams = {},
): Promise<Page<Maintenance>> {
  const response = await api.get<Page<Maintenance>>(
    `/assets/${assetId}/maintenance`,
    { params },
  );
  return response.data;
}

export async function fetchMaintenance(
  params: PageParams & {
    asset_id?: number;
    ticket_id?: number;
    performed_by?: number;
  } = {},
): Promise<Page<Maintenance>> {
  const response = await api.get<Page<Maintenance>>("/maintenance-records", {
    params,
  });
  return response.data;
}

export async function createMaintenance(
  payload: MaintenanceCreateInput,
): Promise<Maintenance> {
  const response = await api.post<Maintenance>(
    "/maintenance-records",
    payload,
  );
  return response.data;
}

export async function fetchAssetRisk(
  assetId: number,
  limit = 30,
): Promise<RiskScore[]> {
  const response = await api.get<{ items: RiskScore[] }>(
    `/assets/${assetId}/risk`,
    { params: { limit } },
  );
  return response.data.items;
}

export async function fetchHealthLog(logId: number): Promise<HealthLog> {
  const response = await api.get<HealthLog>(`/health-logs/${logId}`);
  return response.data;
}

export interface CreateHealthLogInput {
  assetId: number;
  photos: File[];
  observedAt?: string;
  latitude?: number;
  longitude?: number;
  locationAccuracyM?: number;
  notes?: string;
}

export async function createHealthLog(
  input: CreateHealthLogInput,
): Promise<HealthLog> {
  const form = new FormData();
  form.append("asset_id", String(input.assetId));
  input.photos.forEach((photo) => form.append("photos", photo));
  if (input.observedAt) form.append("observed_at", input.observedAt);
  if (input.latitude !== undefined) form.append("latitude", String(input.latitude));
  if (input.longitude !== undefined) form.append("longitude", String(input.longitude));
  if (input.locationAccuracyM !== undefined) {
    form.append("location_accuracy_m", String(input.locationAccuracyM));
  }
  if (input.notes) form.append("notes", input.notes);
  const response = await api.post<HealthLog>(
    UPLOAD_BASE_URL ? `${UPLOAD_BASE_URL}/health-logs` : "/health-logs",
    form,
    { timeout: 60000 },
  );
  return response.data;
}

export interface ConfirmHealthLogInput {
  final_status: string;
  notes?: string;
  confirm_anyway?: boolean;
}

export async function confirmHealthLog(
  logId: number,
  input: ConfirmHealthLogInput,
): Promise<HealthLog> {
  const response = await api.patch<HealthLog>(
    `/health-logs/${logId}/confirm`,
    input,
  );
  return response.data;
}

export async function rejectHealthLog(
  logId: number,
  notes?: string,
): Promise<HealthLog> {
  const response = await api.patch<HealthLog>(
    `/health-logs/${logId}/reject`,
    { notes },
  );
  return response.data;
}

export async function fetchPhotoBlob(photoId: number): Promise<Blob> {
  const response = await api.get<Blob>(`/photos/${photoId}/content`, {
    responseType: "blob",
    timeout: 30000,
  });
  return response.data;
}


export async function fetchDuplicates(
  params: PageParams & { status?: DuplicateStatus | "all"; kind?: DuplicateKind } = {},
): Promise<DuplicateListResponse> {
  const response = await api.get<DuplicateListResponse>("/duplicates", {
    params,
  });
  return response.data;
}

export async function scanDuplicates(
  campusId?: number,
): Promise<DuplicateScanResult> {
  const response = await api.post<DuplicateScanResult>("/duplicates/scan", {
    campus_id: campusId ?? null,
    include_photos: true,
    include_assets: true,
  });
  return response.data;
}

export async function reviewDuplicate(
  candidateId: number,
  status: "confirmed" | "dismissed",
  note?: string,
): Promise<DuplicateCandidate> {
  const response = await api.patch<DuplicateCandidate>(
    `/duplicates/${candidateId}`,
    { status, note: note || null },
  );
  return response.data;
}

export async function fetchRiskRanking(
  params: { campus_id?: number; min_risk?: number; limit?: number } = {},
): Promise<RiskRankingResponse> {
  const response = await api.get<RiskRankingResponse>("/risk/ranking", {
    params,
  });
  return response.data;
}


export interface CampusUpdateInput {
  name?: string;
  description?: string | null;
  total_known_assets?: number | null;
  is_active?: boolean;
}

export async function updateCampus(
  campusId: number,
  payload: CampusUpdateInput,
): Promise<Campus> {
  const response = await api.patch<Campus>(`/campuses/${campusId}`, payload);
  return response.data;
}

export async function fetchAnalyticsSummary(
  params: { campus_id?: number; days?: number } = {},
): Promise<AnalyticsSummary> {
  const response = await api.get<AnalyticsSummary>("/analytics/summary", { params });
  return response.data;
}

export async function fetchCoverage(
  params: { campus_id?: number } = {},
): Promise<Coverage> {
  const response = await api.get<Coverage>("/analytics/coverage", { params });
  return response.data;
}

export async function fetchTrends(
  params: { campus_id?: number; days?: number; granularity?: "day" | "week" } = {},
): Promise<Trends> {
  const response = await api.get<Trends>("/analytics/trends", { params });
  return response.data;
}

export async function fetchClassDistribution(
  params: { campus_id?: number; days?: number } = {},
): Promise<ClassDistribution> {
  const response = await api.get<ClassDistribution>("/analytics/class-distribution", {
    params,
  });
  return response.data;
}

export async function fetchResponseTimes(
  params: { campus_id?: number; days?: number } = {},
): Promise<ResponseTimes> {
  const response = await api.get<ResponseTimes>("/analytics/response-times", {
    params,
  });
  return response.data;
}

export async function fetchLoggingSpeed(
  params: { campus_id?: number; days?: number } = {},
): Promise<LoggingSpeed> {
  const response = await api.get<LoggingSpeed>("/analytics/logging-speed", {
    params,
  });
  return response.data;
}

export async function fetchNotifications(
  params: PageParams & { unread_only?: boolean } = {},
): Promise<Page<Notification>> {
  const response = await api.get<Page<Notification>>("/notifications", { params });
  return response.data;
}

export async function markNotificationRead(
  notificationId: number,
): Promise<Notification> {
  const response = await api.patch<Notification>(
    `/notifications/${notificationId}/read`,
  );
  return response.data;
}

export async function markAllNotificationsRead(): Promise<{ updated: number }> {
  const response = await api.patch<{ updated: number }>("/notifications/read-all");
  return response.data;
}

export async function downloadAnalyticsExport(params: {
  dataset: "assets" | "health_logs" | "tickets" | "risk_scores" | "corrections";
  format: "csv" | "json";
  campus_id?: number;
  from?: string;
  to?: string;
}): Promise<{ blob: Blob; filename: string }> {
  const response = await api.get<Blob>("/analytics/exports", {
    params,
    responseType: "blob",
    timeout: 60000,
  });
  const disposition = response.headers["content-disposition"] as string | undefined;
  const match = disposition?.match(/filename="([^"]+)"/);
  return {
    blob: response.data,
    filename: match?.[1] ?? `export.${params.format}`,
  };
}
