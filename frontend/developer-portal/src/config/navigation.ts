import {
  Activity,
  BarChart3,
  BrainCircuit,
  Building2,
  FlaskConical,
  Gauge,
  GitBranch,
  Globe2,
  Layers,
  RefreshCw,
  ScrollText,
  SlidersHorizontal,
  type LucideIcon,
} from "lucide-react";

export interface DevNavItem {
  slug: string;
  label: string;
  icon: LucideIcon;
  mode: "Live" | "Pending";
}

export const DEVELOPER_NAV_ITEMS: DevNavItem[] = [
  { slug: "overview", label: "Global Overview", icon: Globe2, mode: "Live" },
  { slug: "incident-intelligence", label: "Incident Intelligence", icon: BrainCircuit, mode: "Live" },
  { slug: "geospatial-analytics", label: "Geospatial Analytics", icon: Layers, mode: "Live" },
  { slug: "clustering-analysis", label: "Clustering Analysis", icon: GitBranch, mode: "Live" },
  { slug: "urgency-analysis", label: "Urgency Analysis", icon: Gauge, mode: "Live" },
  { slug: "resource-analytics", label: "Resource Analytics", icon: BarChart3, mode: "Live" },
  { slug: "allocation-analysis", label: "Allocation Analysis", icon: SlidersHorizontal, mode: "Live" },
  { slug: "dynamic-reallocation", label: "Dynamic Reallocation", icon: RefreshCw, mode: "Live" },
  { slug: "scenario-simulation", label: "Scenario Simulation", icon: FlaskConical, mode: "Live" },
  { slug: "department-monitoring", label: "Department Monitoring", icon: Building2, mode: "Live" },
  { slug: "system-health", label: "System Health", icon: Activity, mode: "Live" },
  { slug: "audit-logs", label: "Audit Logs", icon: ScrollText, mode: "Live" },
];
