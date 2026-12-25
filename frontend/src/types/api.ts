export type Role = "admin" | "field_user" | "viewer";

export type HealthStatus = "blocked" | "clear" | "overflow" | "partial";
export type ReviewStatus = "pending" | "confirmed" | "rejected";
export type TicketStatus =
  | "open"
  | "acknowledged"
  | "in_progress"
  | "resolved"
  | "closed"
  | "cancelled";
export type TicketPriority = "low" | "medium" | "high" | "critical";

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

export interface User {
  id: number;
  username: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  request_id?: string;
}

export interface Campus {
  id: number;
  code: string;
  name: string;
  description: string | null;
  boundary: Record<string, unknown> | null;
  center: { latitude: number; longitude: number } | null;
  default_zoom: number;
  total_known_assets: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AssetType {
  id: number;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface Asset {
  id: number;
  asset_code: string;
  name: string;
  asset_type_id: number;
  asset_type_code: string;
  asset_type_name: string;
  campus_id: number;
  campus_name: string;
  description: string | null;
  location: { latitude: number; longitude: number };
  location_accuracy_m: number | null;
  notes: string | null;
  is_active: boolean;
  created_by: number;
  created_by_username: string;
  created_at: string;
  updated_at: string;
  latest_status: HealthStatus | null;
  latest_status_at: string | null;
  risk: number | null;
  open_ticket_id: number | null;
}

export interface Photo {
  id: number;
  is_primary: boolean;
  content_type: string;
  size_bytes: number;
  width: number;
  height: number;
  sha256: string;
  phash: string | null;
  privacy_blurred: boolean;
  blur_method: string | null;
  original_filename: string | null;
  uploaded_by: number;
  uploaded_by_username: string | null;
  created_at: string;
  url: string | null;
}

export interface AiSuggestion {
  status: "ok" | "unavailable";
  label: HealthStatus | null;
  confidence: number | null;
  needs_review: boolean;
  model_version: string | null;
}

export interface Maintenance {
  id: number;
  asset_id: number;
  asset_code: string | null;
  ticket_id: number | null;
  performed_by: number;
  performed_by_username: string | null;
  activity_type: string;
  description: string | null;
  performed_at: string;
  created_at: string;
}

export type DuplicateKind = "photo" | "asset";
export type DuplicateStatus = "pending" | "confirmed" | "dismissed";

export interface DuplicatePhotoSummary {
  id: number;
  health_log_id: number;
  asset_id: number;
  asset_code: string;
  asset_name: string;
  is_primary: boolean;
  created_at: string;
  preview_url: string | null;
}

export interface DuplicateAssetSummary {
  id: number;
  asset_code: string;
  name: string;
  campus_id: number;
  asset_type_id: number;
}

export interface DuplicateCandidate {
  id: number;
  kind: DuplicateKind;
  status: DuplicateStatus;
  similarity: number;
  details: Record<string, unknown>;
  created_at: string;
  reviewed_by: number | null;
  reviewed_at: string | null;
  photo_a: DuplicatePhotoSummary | null;
  photo_b: DuplicatePhotoSummary | null;
  asset_a: DuplicateAssetSummary | null;
  asset_b: DuplicateAssetSummary | null;
}

export interface DuplicateListResponse {
  items: DuplicateCandidate[];
  total: number;
  page: number;
  page_size: number;
}

export interface DuplicateScanResult {
  scanned_photos: number;
  scanned_assets: number;
  new_photo_candidates: number;
  new_asset_candidates: number;
}

export interface RiskRankingItem {
  asset_id: number;
  asset_code: string;
  asset_name: string;
  campus_id: number;
  asset_type_id: number;
  risk: number;
  risk_band: "low" | "medium" | "high";
  scored_at: string;
  model_version: string;
  top_factors: Record<string, unknown>;
  features: Record<string, unknown>;
}

export interface RiskRankingResponse {
  items: RiskRankingItem[];
  total: number;
  scored_at: string | null;
  model_version: string | null;
}

export interface HotspotAsset {
  asset_id: number;
  asset_code: string;
  asset_name: string;
}

export interface Hotspot {
  cluster_id: string;
  centroid_latitude: number;
  centroid_longitude: number;
  radius_m: number;
  event_count: number;
  asset_count: number;
  blocked_count: number;
  overflow_count: number;
  latest_observed_at: string;
  assets: HotspotAsset[];
}

export interface HotspotResponse {
  items: Hotspot[];
  total: number;
  days: number;
  eps_m: number;
  min_samples: number;
  event_count: number;
}

export interface RiskScore {
  asset_id: number;
  scored_at: string;
  risk: number;
  top_factors: Record<string, unknown>;
  model_version: string;
  features: Record<string, unknown> | null;
}

export interface AssetFeatureProperties {
  asset_id: number;
  asset_code: string;
  name: string;
  asset_type: string;
  latest_status: HealthStatus | null;
  latest_status_at: string | null;
  risk: number | null;
  open_ticket_id: number | null;
  is_active: boolean;
}

export interface AssetFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] };
  properties: AssetFeatureProperties;
}

export interface AssetGeoJSON {
  type: "FeatureCollection";
  features: AssetFeature[];
}

export interface AssetCreate {
  asset_code: string;
  name: string;
  asset_type_id: number;
  campus_id: number;
  description?: string | null;
  latitude: number;
  longitude: number;
  location_accuracy_m?: number | null;
  notes?: string | null;
}

export interface TicketSummary {
  id: number;
  ticket_number: string;
  status: TicketStatus;
  priority: TicketPriority;
  created_at: string;
}

export interface HealthLog {
  id: number;
  asset_id: number;
  asset_code: string | null;
  asset_name: string | null;
  reported_by: { id: number; username: string };
  observed_at: string;
  location: { latitude: number; longitude: number };
  location_accuracy_m: number | null;
  status: HealthStatus | null;
  notes: string | null;
  ai_label: HealthStatus | null;
  ai_conf: number | null;
  model_version: string | null;
  label_corrected: boolean;
  review_status: ReviewStatus;
  confirmed_by: number | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
  photos: Photo[];
  ai: AiSuggestion;
  ticket: TicketSummary | null;
}

export interface Ticket {
  id: number;
  ticket_number: string;
  health_log_id: number;
  asset_id: number;
  asset_code: string | null;
  asset_name: string | null;
  title: string;
  description: string | null;
  status: TicketStatus;
  priority: TicketPriority;
  created_by: number;
  assigned_to: number | null;
  assigned_to_username: string | null;
  created_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  due_at: string | null;
  resolution_notes: string | null;
  updated_at: string;
}

export type TicketEventType =
  | "created"
  | "assigned"
  | "acknowledged"
  | "status_changed"
  | "comment"
  | "resolved"
  | "closed"
  | "reopened"
  | "cancelled";

export interface TicketEvent {
  id: number;
  ticket_id: number;
  actor_id: number | null;
  event_type: TicketEventType;
  from_status: string | null;
  to_status: string | null;
  note: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface TicketTimeline {
  items: TicketEvent[];
}

export interface TicketUpdateInput {
  status?: TicketStatus;
  priority?: TicketPriority;
  assigned_to?: number;
  due_at?: string;
  description?: string;
  resolution_notes?: string;
}

export interface MaintenanceCreateInput {
  asset_id: number;
  ticket_id?: number;
  activity_type: string;
  description?: string;
  performed_at?: string;
}

export type NotificationChannel = "in_app" | "email" | "telegram";
export type NotificationStatus = "pending" | "sent" | "failed";

export interface Notification {
  id: number;
  channel: NotificationChannel;
  event_type: string;
  ticket_id: number | null;
  health_log_id: number | null;
  title: string;
  body: string;
  status: NotificationStatus;
  error: string | null;
  attempts: number;
  created_at: string;
  sent_at: string | null;
  read_at: string | null;
}

export interface AnalyticsSummary {
  campus_id: number | null;
  from_date: string;
  to_date: string;
  active_assets: number;
  assets_logged: number;
  confirmed_logs: number;
  pending_logs: number;
  problem_logs: number;
  open_tickets: number;
  resolved_tickets: number;
  weather_status: string | null;
  generated_at: string;
}

export interface CoverageCampus {
  campus_id: number;
  campus_code: string;
  campus_name: string;
  total_known_assets: number | null;
  registered_assets: number;
  logged_assets: number;
  coverage: number | null;
  configuration_required: boolean;
}

export interface Coverage {
  items: CoverageCampus[];
  registered_assets: number;
  logged_assets: number;
  total_known_assets: number | null;
  coverage: number | null;
  configuration_required: boolean;
}

export interface TrendPoint {
  period: string;
  logs: number;
  tickets: number;
}

export interface Trends {
  campus_id: number | null;
  from_date: string;
  to_date: string;
  granularity: "day" | "week";
  items: TrendPoint[];
}

export interface ClassDistributionItem {
  status: HealthStatus;
  count: number;
  share: number;
}

export interface ClassDistribution {
  campus_id: number | null;
  from_date: string;
  to_date: string;
  total: number;
  items: ClassDistributionItem[];
}

export interface ResponseTimes {
  campus_id: number | null;
  from_date: string;
  to_date: string;
  created_tickets: number;
  acknowledged_tickets: number;
  resolved_tickets: number;
  mean_acknowledge_seconds: number | null;
  median_acknowledge_seconds: number | null;
  mean_resolve_seconds: number | null;
  median_resolve_seconds: number | null;
}

export interface LoggingSpeed {
  campus_id: number | null;
  from_date: string;
  to_date: string;
  confirmed_logs: number;
  ai_suggested_logs: number;
  ai_accepted_logs: number;
  ai_acceptance_rate: number | null;
  mean_observation_to_upload_seconds: number | null;
  median_observation_to_upload_seconds: number | null;
  available: boolean;
}

export interface AuditLog {
  id: number;
  actor_user_id: number | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  request_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface Meta {
  name: string;
  version: string;
  api_version: string;
  environment: string;
  ai: {
    status: "ok" | "partial" | "unavailable";
    photo_classifier: { available: boolean };
    risk_model: { available: boolean };
    mode: string;
    confidence_threshold: number;
  };
  storage: {
    backend: string;
    configured: boolean;
  };
  features: Record<string, boolean>;
}
