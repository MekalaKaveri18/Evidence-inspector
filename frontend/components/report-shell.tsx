"use client";

import Link from "next/link";
import { startTransition, useEffect, useState } from "react";
import { Activity, ArrowUpRight, Clock3, Download } from "lucide-react";

import { AnalysisSentenceList } from "@/components/analysis-sentence-list";
import { MetricsPanel } from "@/components/metrics-panel";
import { ReviewQueue } from "@/components/review-queue";
import { StatementDetail } from "@/components/statement-detail";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { useReport } from "@/hooks/use-report";
import { assetUrl, reportEventsUrl } from "@/lib/api";
import { useReportUIStore } from "@/lib/store";
import type { ProgressResponse } from "@/types";

function stageLabel(name: string) {
  return name
    .split("_")
    .map((part) => part[0]?.toUpperCase() + part.slice(1))
    .join(" ");
}

export function ReportShell({ reportId }: { reportId: string }) {
  const { data, isLoading, error, refetch } = useReport(reportId);
  const selectedStatementId = useReportUIStore((state) => state.selectedStatementId);
  const setSelectedStatementId = useReportUIStore((state) => state.setSelectedStatementId);
  const [liveProgress, setLiveProgress] = useState<ProgressResponse | null>(null);

  useEffect(() => {
    if (!data?.statements.length) return;
    if (selectedStatementId) return;
    const firstReview = data.review_queue[0]?.statement_id ?? data.statements[0]?.id ?? null;
    startTransition(() => setSelectedStatementId(firstReview));
  }, [data, selectedStatementId, setSelectedStatementId]);

  useEffect(() => {
    if (!data?.progress) return;
    setLiveProgress(data.progress);
  }, [data?.progress]);

  useEffect(() => {
    if (!data?.status) return;
    const queued = data.status === "queued" || data.status === "processing" || data.status === "uploaded";
    if (!queued) return;

    const stream = new EventSource(reportEventsUrl(reportId));
    stream.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data) as {
          status: string;
          progress: ProgressResponse;
        };
        setLiveProgress(payload.progress);
        if (payload.status === "completed" || payload.status === "failed") {
          stream.close();
          void refetch();
        }
      } catch {}
    };
    stream.onerror = () => {
      stream.close();
    };
    return () => stream.close();
  }, [data?.status, refetch, reportId]);

  if (isLoading) {
    return (
      <div className="grid gap-6 lg:grid-cols-[1.45fr_0.95fr]">
        <Skeleton className="min-h-[42rem]" />
        <div className="space-y-6">
          <Skeleton className="h-64" />
          <Skeleton className="h-80" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Report unavailable</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm text-muted-foreground">
          <p>{error instanceof Error ? error.message : "The report could not be loaded."}</p>
          <Button onClick={() => refetch()}>Try again</Button>
        </CardContent>
      </Card>
    );
  }

  const selectedStatement = data.statements.find((statement) => statement.id === selectedStatementId) ?? null;
  const exportUrl = assetUrl(data.export_path ?? `/report/${data.id}/export`);
  const queued = data.status === "queued" || data.status === "processing" || data.status === "uploaded";
  const progress = liveProgress ?? data.progress;
  const currentStage = progress.stages.find((stage) => stage.name === progress.current_stage) ?? progress.stages[0];

  return (
    <div className="space-y-6">
      <section className="transition">
        <Card className="overflow-hidden">
          <CardContent className="flex flex-col gap-5 px-6 py-6 md:flex-row md:items-end md:justify-between">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <Badge variant={queued ? "warning" : data.status === "failed" ? "destructive" : "success"}>
                  {data.status}
                </Badge>
                <p className="font-mono text-xs text-muted-foreground">Report {data.id}</p>
              </div>
              <h1 className="max-w-3xl text-3xl font-semibold tracking-tight text-foreground">
                Evidence validation review queue
              </h1>
              <p className="max-w-3xl text-sm leading-7 text-muted-foreground">
                Each sentence is validated through hybrid retrieval, contradiction search, and evidence quality scoring
                before it reaches attorney review.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                href={`/debug/${data.id}`}
                className="inline-flex items-center gap-2 text-sm text-muted-foreground transition hover:text-foreground"
              >
                Engineer debug mode
                <ArrowUpRight className="h-4 w-4" />
              </Link>
              <Button
                disabled={!exportUrl || queued}
                variant="outline"
                onClick={() => {
                  if (exportUrl) window.open(exportUrl, "_blank", "noopener,noreferrer");
                }}
              >
                <Download className="h-4 w-4" />
                Export PDF
              </Button>
            </div>
          </CardContent>
        </Card>
      </section>

      {queued ? (
        <Card>
          <CardContent className="space-y-4 px-6 py-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 text-sm text-muted-foreground">
                <Clock3 className="h-4 w-4 text-primary" />
                The backend is processing the multi-stage validation pipeline.
              </div>
              <div className="inline-flex items-center gap-2 text-sm text-foreground">
                <Activity className="h-4 w-4 text-primary" />
                {currentStage ? stageLabel(currentStage.name) : "Queued"}
              </div>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>{currentStage?.message ?? "Waiting for the next stage to start."}</span>
                <span className="font-mono">{progress.percent_complete.toFixed(0)}%</span>
              </div>
              <Progress value={progress.percent_complete} />
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              {progress.stages.map((stage) => (
                <div key={stage.name} className="rounded-2xl border border-border/70 bg-white/75 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-foreground">{stageLabel(stage.name)}</p>
                    <Badge
                      variant={
                        stage.status === "completed"
                          ? "success"
                          : stage.status === "failed"
                            ? "destructive"
                            : stage.status === "in_progress"
                              ? "review"
                              : "neutral"
                      }
                    >
                      {stage.status.replace("_", " ")}
                    </Badge>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">{stage.message ?? "Pending."}</p>
                  {stage.items_total ? (
                    <p className="mt-2 font-mono text-xs text-muted-foreground">
                      {stage.items_completed}/{stage.items_total}
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {data.status === "failed" && data.error_message ? (
        <Card>
          <CardContent className="px-6 py-5 text-sm text-rose-700">{data.error_message}</CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[1.45fr_0.95fr]">
        <AnalysisSentenceList
          paragraphs={data.analysis_paragraphs}
          statements={data.statements}
          selectedStatementId={selectedStatementId}
          onSelect={setSelectedStatementId}
        />
        <div className="space-y-6">
          <MetricsPanel metrics={data.metrics} />
          <ReviewQueue
            items={data.review_queue}
            selectedStatementId={selectedStatementId}
            onSelect={setSelectedStatementId}
          />
          <StatementDetail statement={selectedStatement} documents={data.documents} />
        </div>
      </div>
    </div>
  );
}
