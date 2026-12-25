import type { Role } from "../types/api";

export interface NavItem {
  to: string;
  label: string;
  end?: boolean;
  roles?: Role[];
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/assets", label: "Assets" },
  { to: "/map", label: "Map" },
  { to: "/reports", label: "Reports" },
  { to: "/tickets", label: "Tickets" },
  { to: "/analytics", label: "Analytics" },
  { to: "/notifications", label: "Notifications" },
  { to: "/admin/campuses", label: "Campuses", roles: ["admin"] },
  { to: "/admin/duplicates", label: "Duplicates", roles: ["admin"] },
  { to: "/admin/users", label: "Users", roles: ["admin"] },
  { to: "/admin/audit", label: "Audit log", roles: ["admin"] },
];

export function visibleNavItems(role: Role): NavItem[] {
  return NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(role));
}
