import { Clock, Cpu } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function PendingAnalyticalNotice({
  title,
  description,
  schemaReadiness,
  plannedStack,
}: {
  title: string;
  description: string;
  schemaReadiness: string[];
  plannedStack: string[];
}) {
  return (
    <Card className="border-l-4 border-l-amber-500 bg-white">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{title}</CardTitle>
          <Badge variant="moderate" className="gap-1">
            <Clock className="h-3 w-3" />
            Pending Phase 2 Analytical Engine
          </Badge>
        </div>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-2 sm:grid-cols-2">
          {schemaReadiness.map((item) => (
            <div key={item} className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
              <Cpu className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
              <span>{item}</span>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          <span className="text-xs font-medium text-slate-500">Prepared Tooling:</span>
          {plannedStack.map((lib) => (
            <Badge key={lib} variant="neutral" className="font-mono text-[11px]">
              {lib}
            </Badge>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
