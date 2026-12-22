import logoMarkUrl from "../../../shared/branding/pravah-logo-mark.svg";
import { cn } from "@/lib/utils";

export function BrandLogo({
  inverted = false,
  subtitle = "Developer Analytics & Telemetry",
  className,
}: {
  inverted?: boolean;
  subtitle?: string;
  className?: string;
}) {
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <img
        src={logoMarkUrl}
        alt="PRAVAH Logo"
        className="h-9 w-9 shrink-0 rounded-lg border border-slate-700/30 bg-slate-900 object-contain"
      />
      <div className="min-w-0">
        <div className={cn("text-base font-extrabold tracking-wider", inverted ? "text-white" : "text-slate-900")}>
          PRAVAH
        </div>
        <div className={cn("truncate text-[11px] font-medium", inverted ? "text-slate-300" : "text-slate-500")}>
          {subtitle}
        </div>
      </div>
    </div>
  );
}
