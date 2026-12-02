import {
  FileText,
  CreditCard,
  LayoutDashboard,
  LineChart,
  MapPin,
  Settings,
  ShieldCheck,
  Upload,
  UserRound,
  Wrench,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  href: string;
  key: "dashboard" | "upload" | "reports" | "trends" | "findCare" | "profile" | "membership" | "settings" | "privacy" | "admin";
  icon: LucideIcon;
  adminOnly?: boolean;
  exact?: boolean;
}

export const PRIMARY_NAV: NavItem[] = [
  { href: "/dashboard", key: "dashboard", icon: LayoutDashboard },
  { href: "/upload", key: "upload", icon: Upload },
  { href: "/reports", key: "reports", icon: FileText },
  { href: "/trends", key: "trends", icon: LineChart },
  { href: "/find-care", key: "findCare", icon: MapPin },
];

export const SECONDARY_NAV: NavItem[] = [
  { href: "/profile", key: "profile", icon: UserRound },
  { href: "/membership", key: "membership", icon: CreditCard },
  { href: "/settings", key: "settings", icon: Settings, exact: true },
  { href: "/settings/privacy", key: "privacy", icon: ShieldCheck },
  { href: "/admin", key: "admin", icon: Wrench, adminOnly: true },
];

export function isActive(pathname: string, item: Pick<NavItem, "href" | "exact">): boolean {
  if (item.exact) return pathname === item.href;
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}
