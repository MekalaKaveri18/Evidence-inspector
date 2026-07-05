"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDebugReport, useReport } from "@/hooks/use-report";

export function DebugShell({ reportId }: { reportId: string }) {
  const report = useReport(reportId);
  const debug = useDebugReport(reportId);

  if (report.isLoading || debug.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-36" />
        <Skeleton className="h-96" />
      </div>
    );
  }

  if (report.error || debug.error || !report.data || !debug.data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Debug data unavailable</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          {report.error instanceof Error
            ? report.error.message
            : debug.error instanceof Error
              ? debug.error.message
              : "No debug data found."}
        </CardContent>
      </Card>
    );
  }

  const sections = [
    ["Modes", debug.data.data?.["modes"]],
    ["Timings", debug.data.data?.["timings"]],
    ["Progress", debug.data.data?.["progress"] ?? report.data.progress],
    ["Evaluation", debug.data.data?.["evaluation"] ?? report.data.evaluation],
    ["Claim Matches", debug.data.data?.["claim_matches"]],
    ["Validation Traces", debug.data.data?.["validation_traces"]],
    ["Review Queue", debug.data.data?.["review_queue"] ?? report.data.review_queue],
    ["Analysis", debug.data.data?.["analysis"]]
  ] as const;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Engineer Debug Mode</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-4">
          <div className="rounded-2xl border border-border/70 bg-white/75 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Status</p>
            <p className="mt-2 text-lg font-semibold">{report.data.status}</p>
          </div>
          <div className="rounded-2xl border border-border/70 bg-white/75 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Statements</p>
            <p className="mt-2 text-lg font-semibold">{report.data.statements.length}</p>
          </div>
          <div className="rounded-2xl border border-border/70 bg-white/75 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Review Items</p>
            <p className="mt-2 text-lg font-semibold">{report.data.review_queue.length}</p>
          </div>
          <div className="rounded-2xl border border-border/70 bg-white/75 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Precision</p>
            <p className="mt-2 text-lg font-semibold">{report.data.evaluation.evidence_precision.toFixed(1)}%</p>
          </div>
        </CardContent>
      </Card>

      {sections.map(([title, payload]) => (
        <Card key={title}>
          <CardHeader>
            <CardTitle>{title}</CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto rounded-2xl bg-slate-950 p-5 font-mono text-xs leading-6 text-slate-50">
              {JSON.stringify(payload ?? {}, null, 2)}
            </pre>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
