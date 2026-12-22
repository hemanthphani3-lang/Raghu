import {
  Ambulance,
  Building2,
  Flame,
  ShieldAlert,
  Truck,
  Zap,
  type LucideIcon,
} from "lucide-react";

export interface DepartmentVisualProfile {
  badgeClass: string;
  accentBorderClass: string;
  headerBgClass: string;
  operationalDomain: string;
  icon: LucideIcon;
}

const VISUAL_PROFILES: Record<string, DepartmentVisualProfile> = {
  police: {
    badgeClass: "bg-blue-50 text-blue-700 border-blue-200",
    accentBorderClass: "border-l-blue-600",
    headerBgClass: "bg-slate-900",
    operationalDomain: "Law Enforcement, Corridor Clearance & Perimeter Command",
    icon: ShieldAlert,
  },
  fire_rescue: {
    badgeClass: "bg-red-50 text-red-700 border-red-200",
    accentBorderClass: "border-l-red-600",
    headerBgClass: "bg-slate-900",
    operationalDomain: "Fire Suppression, Search & Extrication Command",
    icon: Flame,
  },
  medical_health: {
    badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
    accentBorderClass: "border-l-emerald-600",
    headerBgClass: "bg-slate-900",
    operationalDomain: "Emergency Medical Services, Triage & Trauma Dispatch",
    icon: Ambulance,
  },
  transport: {
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
    accentBorderClass: "border-l-amber-600",
    headerBgClass: "bg-slate-900",
    operationalDomain: "Evacuation Fleet, Traffic Diversion & Recovery Operations",
    icon: Truck,
  },
  power_epdcl: {
    badgeClass: "bg-orange-50 text-orange-700 border-orange-200",
    accentBorderClass: "border-l-orange-600",
    headerBgClass: "bg-slate-900",
    operationalDomain: "APEPDCL Feeder Isolation, Grid Safety & Restoration",
    icon: Zap,
  },
};

const FALLBACK_VISUAL_PROFILE: DepartmentVisualProfile = {
  badgeClass: "bg-slate-100 text-slate-700 border-slate-300",
  accentBorderClass: "border-l-slate-600",
  headerBgClass: "bg-slate-900",
  operationalDomain: "Visakhapatnam Emergency Response Workspace",
  icon: Building2,
};

export function getDepartmentVisualProfile(code: string | null | undefined): DepartmentVisualProfile {
  if (!code) return FALLBACK_VISUAL_PROFILE;
  return VISUAL_PROFILES[code] ?? FALLBACK_VISUAL_PROFILE;
}
