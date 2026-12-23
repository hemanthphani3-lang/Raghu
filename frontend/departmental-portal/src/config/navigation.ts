import {
  Bell,
  Boxes,
  Compass,
  GitCompareArrows,
  History,
  LayoutDashboard,
  MapPin,
  MessageSquare,
  Settings,
  Siren,
  Users,
  UsersRound,
  type LucideIcon,
} from "lucide-react";

export interface PortalNavItem {
  slug: string;
  label: string;
  icon: LucideIcon;
  statusTag?: "Live" | "Realtime" | "Phase 2" | "Phase 3" | "Phase 4";
}

export const DEPARTMENTAL_NAV_ITEMS: PortalNavItem[] = [
  { slug: "overview", label: "Overview", icon: LayoutDashboard, statusTag: "Live" },
  { slug: "incidents", label: "Incident Management", icon: Siren, statusTag: "Live" },
  { slug: "geospatial", label: "Geospatial Monitoring", icon: MapPin, statusTag: "Phase 4" },
  { slug: "resources", label: "Resource Management", icon: Boxes, statusTag: "Phase 3" },
  { slug: "allocation", label: "Allocation Centre", icon: GitCompareArrows, statusTag: "Phase 3" },
  { slug: "employees", label: "Employee Management", icon: Users, statusTag: "Live" },
  { slug: "rescue-teams", label: "Rescue Team Management", icon: UsersRound, statusTag: "Live" },
  { slug: "teams", label: "Rescue Team Tracking", icon: Compass, statusTag: "Phase 4" },
  { slug: "communication", label: "Interdepartmental Communication", icon: MessageSquare, statusTag: "Phase 4" },
  { slug: "notifications", label: "Notifications", icon: Bell, statusTag: "Realtime" },
  { slug: "history", label: "Incident History", icon: History, statusTag: "Phase 4" },
  { slug: "settings", label: "Settings", icon: Settings, statusTag: "Live" },
];
