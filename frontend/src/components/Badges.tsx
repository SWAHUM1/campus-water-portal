import { Badge, type BadgeTone } from "./Badge";
import type {
  HealthStatus,
  ReviewStatus,
  Role,
  TicketPriority,
  TicketStatus,
} from "../types/api";
import { roleLabel, titleCase } from "../utils/format";

const healthTones: Record<HealthStatus, BadgeTone> = {
  clear: "success",
  partial: "warning",
  blocked: "danger",
  overflow: "purple",
};

const reviewTones: Record<ReviewStatus, BadgeTone> = {
  pending: "warning",
  confirmed: "success",
  rejected: "danger",
};

const ticketTones: Record<TicketStatus, BadgeTone> = {
  open: "danger",
  acknowledged: "info",
  in_progress: "info",
  resolved: "success",
  closed: "neutral",
  cancelled: "neutral",
};

const priorityTones: Record<TicketPriority, BadgeTone> = {
  low: "neutral",
  medium: "info",
  high: "warning",
  critical: "danger",
};

const roleTones: Record<Role, BadgeTone> = {
  admin: "purple",
  field_user: "info",
  viewer: "neutral",
};

export function HealthBadge({ status }: { status: HealthStatus | null }) {
  if (!status) {
    return <Badge>Not logged</Badge>;
  }
  return <Badge tone={healthTones[status]}>{titleCase(status)}</Badge>;
}

export function ReviewBadge({ status }: { status: ReviewStatus }) {
  return <Badge tone={reviewTones[status]}>{titleCase(status)}</Badge>;
}

export function TicketStatusBadge({ status }: { status: TicketStatus }) {
  return <Badge tone={ticketTones[status]}>{titleCase(status)}</Badge>;
}

export function PriorityBadge({ priority }: { priority: TicketPriority }) {
  return <Badge tone={priorityTones[priority]}>{titleCase(priority)}</Badge>;
}

export function RoleBadge({ role }: { role: Role }) {
  return <Badge tone={roleTones[role]}>{roleLabel(role)}</Badge>;
}
