import logoMarkUrl from "../../../shared/branding/pravah-logo-mark.svg";
import { cn } from "@/lib/utils";

export interface BrandLogoProps {
  compact?: boolean;
  inverted?: boolean;
  subtitle?: string;
  className?: string;
}

export function BrandLogo({
  compact = false,
  inverted = false,
  subtitle = "Visakhapatnam Command Portal",
  className,
}: BrandLogoProps) {
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <img
        src={logoMarkUrl}
        alt="PRAVAH Logo"
        className="h-9 w-9 shrink-0 rounded-lg border border-slate-700/30 bg-slate-900 object-contain"
      />
      {!compact && (
        <div className="min-w-0">
          <div
            className={cn(
              "text-base font-extrabold tracking-wider",
              inverted ? "text-white" : "text-slate-900",
            )}
          >
            PRAVAH
          </div>
          <div
            className={cn(
              "truncate text-[11px] font-medium",
              inverted ? "text-slate-300" : "text-slate-500",
            )}
          >
            {subtitle}
          </div>
        </div>
      )}
    </div>
  );
}
