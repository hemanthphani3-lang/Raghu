import { useQuery } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDevAuth } from "@/features/auth/AuthContext";

export function DepartmentMonitoringSection() {
  const { api } = useDevAuth();
  const deptsQuery = useQuery({
    queryKey: ["dev-departments", false],
    queryFn: () => api.listDepartments(false),
  });

  const items = deptsQuery.data?.items ?? [];
  const activeCount = items.filter((d) => d.is_active).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">Department Monitoring</h2>
          <p className="text-sm text-slate-600">
            Live database-configured emergency response workspaces and preserved inactive legacy records.
          </p>
        </div>
        <div className="flex gap-2">
          <Badge variant="success">{activeCount} Active</Badge>
          <Badge variant="neutral">{items.length - activeCount} Inactive</Badge>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-blue-600" />
            PostgreSQL `public.departments` Registry
          </CardTitle>
          <CardDescription>
            Source: <code>{deptsQuery.data?.source ?? "loading"}</code> (prepared for TanStack Table pagination/sorting in Phase 2)
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Department</th>
                  <th className="py-2 pr-4">Code</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Coordinates (WGS84)</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((dept) => (
                  <tr key={dept.id}>
                    <td className="py-2.5 pr-4 font-medium text-slate-900">{dept.name}</td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">{dept.code}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-600">{dept.category}</td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                      {dept.headquarters_location
                        ? `${dept.headquarters_location.latitude.toFixed(4)}, ${dept.headquarters_location.longitude.toFixed(4)}`
                        : "—"}
                    </td>
                    <td className="py-2.5">
                      <Badge variant={dept.is_active ? "success" : "neutral"}>
                        {dept.is_active ? "Active" : "Inactive (Preserved)"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
