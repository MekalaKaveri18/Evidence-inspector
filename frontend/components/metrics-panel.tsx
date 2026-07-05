import { AlertTriangle, CheckCircle2, ShieldAlert, TimerReset, Waves } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import type { MetricsResponse } from "@/types";

export function MetricsPanel({ metrics }: { metrics: MetricsResponse }) {
  const metricCards = [
    {
      label: "Supported",
      value: metrics.supported_statements,
      icon: CheckCircle2
    },
    {
      label: "Weak Evidence",
      value: metrics.weak_statements,
      icon: Waves
    },
    {
      label: "Unsupported",
      value: metrics.unsupported_statements,
      icon: AlertTriangle
    },
    {
      label: "High Risk",
      value: metrics.high_risk_items,
      icon: ShieldAlert
    }
  ];

  const qualityBars = [
    { label: "Strong", value: metrics.evidence_quality.strong, tone: "bg-emerald-500" },
    { label: "Moderate", value: metrics.evidence_quality.moderate, tone: "bg-sky-500" },
    { label: "Weak", value: metrics.evidence_quality.weak, tone: "bg-amber-500" },
    { label: "Unsupported", value: metrics.evidence_quality.unsupported, tone: "bg-rose-500" }
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence Quality</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="space-y-2">
          <div className="flex items-end justify-between">
            <p className="text-sm text-muted-foreground">Average claim coverage</p>
            <p className="font-mono text-2xl font-semibold">{metrics.evidence_coverage.toFixed(1)}%</p>
          </div>
          <Progress value={metrics.evidence_coverage} />
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {metricCards.map((metric) => {
            const Icon = metric.icon;
            return (
              <div key={metric.label} className="rounded-2xl border border-border/70 bg-white/70 p-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">{metric.label}</span>
                  <Icon className="h-4 w-4 text-slate-500" />
                </div>
                <p className="mt-3 font-mono text-2xl font-semibold">{metric.value}</p>
              </div>
            );
          })}
        </div>

        <div className="rounded-2xl border border-border/70 bg-slate-50/80 p-4">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-foreground">Quality mix</p>
            <div className="inline-flex items-center gap-2 text-xs text-muted-foreground">
              <TimerReset className="h-3.5 w-3.5" />
              Avg validation {metrics.average_validation_latency_ms.toFixed(1)} ms
            </div>
          </div>
          <div className="mt-4 space-y-3">
            {qualityBars.map((quality) => {
              const percentage = metrics.total_statements
                ? (quality.value / metrics.total_statements) * 100
                : 0;
              return (
                <div key={quality.label} className="space-y-1">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-foreground">{quality.label}</span>
                    <span className="font-mono text-muted-foreground">
                      {quality.value} ({percentage.toFixed(0)}%)
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-200">
                    <div className={`h-full rounded-full ${quality.tone}`} style={{ width: `${percentage}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            Low source diversity appears in {metrics.low_source_diversity_statements} statements and is promoted into the
            review queue even when the top passage is directionally supportive.
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
