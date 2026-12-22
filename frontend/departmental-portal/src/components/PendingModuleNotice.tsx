import { Clock, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export interface PendingModuleNoticeProps {
  moduleName: string;
  phaseTarget?: string;
  summary: string;
  preparedCapabilities: string[];
  upcomingLibraries?: string[];
}

export function PendingModuleNotice({
  moduleName,
  phaseTarget = "Phase 2 Operational Activation",
  summary,
  preparedCapabilities,
  upcomingLibraries = [],
}: PendingModuleNoticeProps) {
  return (
    <Card className="border-l-4 border-l-amber-500 bg-white">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">{moduleName}</CardTitle>
          <Badge variant="moderate" className="gap-1">
            <Clock className="h-3 w-3" />
            {phaseTarget}
          </Badge>
        </div>
        <CardDescription>{summary}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Foundation Architecture Prepared
          </h4>
          <ul className="grid gap-2 sm:grid-cols-2">
            {preparedCapabilities.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
              >
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
        {upcomingLibraries.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
            <span className="text-xs font-medium text-slate-500">Planned Integrations:</span>
            {upcomingLibraries.map((lib) => (
              <Badge key={lib} variant="neutral" className="font-mono text-[11px]">
                {lib}
              </Badge>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
