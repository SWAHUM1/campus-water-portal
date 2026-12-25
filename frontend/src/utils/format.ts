export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    date,
  );
}

export function formatRisk(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return `${Math.round(value * 100)}%`;
}

export function titleCase(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function roleLabel(role: string): string {
  if (role === "field_user") {
    return "Field user";
  }
  return titleCase(role);
}

export function initials(username: string): string {
  return username.slice(0, 2).toUpperCase();
}


export function formatAccuracy(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "Not recorded";
  }
  if (value < 1) {
    return `${Math.round(value * 100)} cm`;
  }
  return `${Math.round(value)} m`;
}

export function formatCoordinate(
  value: { latitude: number; longitude: number } | null | undefined,
): string {
  if (!value) {
    return "Not recorded";
  }
  return `${value.latitude.toFixed(6)}, ${value.longitude.toFixed(6)}`;
}


export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) {
    return "—";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)}s`;
  }
  if (seconds < 3600) {
    return `${Math.round(seconds / 60)}m`;
  }
  if (seconds < 86400) {
    return `${(seconds / 3600).toFixed(1)}h`;
  }
  return `${(seconds / 86400).toFixed(1)}d`;
}
