"use client";

import { ExternalLink, FileSearch, Scale, ShieldAlert, ShieldCheck, ShieldX } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { assetUrl } from "@/lib/api";
import type { DocumentResponse, EvidenceResponse, StatementResponse } from "@/types";

function statusVariant(status: StatementResponse["status"]) {
  if (status === "Supported") return "success";
  if (status === "Weak Evidence") return "warning";
  if (status === "Conflicting") return "review";
  return "destructive";
}

function qualityVariant(label: StatementResponse["evidence_quality"]) {
  if (label === "Strong") return "success";
  if (label === "Moderate") return "review";
  if (label === "Weak") return "warning";
  return "destructive";
}

function EvidenceCards({
  evidence,
  documents,
  tone,
  title
}: {
  evidence: EvidenceResponse[];
  documents: DocumentResponse[];
  tone: "supporting" | "contradicting";
  title: string;
}) {
  const documentLookup = new Map(documents.map((document) => [document.file_name, document]));

  if (!evidence.length) {
    return (
      <div className="rounded-2xl border border-dashed border-border p-4 text-sm text-muted-foreground">
        No {tone === "supporting" ? "supporting" : "contradicting"} passages were retained for this statement.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
        {tone === "supporting" ? (
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
        ) : (
          <ShieldAlert className="h-4 w-4 text-sky-600" />
        )}
        {title}
      </div>

      {evidence.map((item) => {
        const document = documentLookup.get(item.source_document);
        const link = assetUrl(document?.download_url);
        return (
          <div
            key={item.id}
            className={`rounded-2xl border p-4 ${
              tone === "supporting"
                ? "border-emerald-200 bg-emerald-50/50"
                : "border-sky-200 bg-sky-50/50"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-semibold text-foreground">{item.source_document}</p>
                <p className="font-mono text-xs text-muted-foreground">
                  p.{item.page_number} | reranker {item.similarity_score.toFixed(3)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={qualityVariant(item.evidence_quality)}>{item.evidence_quality}</Badge>
                {link ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => window.open(link, "_blank", "noopener,noreferrer")}
                  >
                    <span className="inline-flex items-center gap-2">
                      Open source
                      <ExternalLink className="h-4 w-4" />
                    </span>
                  </Button>
                ) : null}
              </div>
            </div>
            <p className="mt-3 text-sm leading-7 text-foreground">{item.snippet}</p>
            {item.insufficiency_reason ? (
              <p className="mt-3 text-sm text-muted-foreground">{item.insufficiency_reason}</p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export function StatementDetail({
  statement,
  documents
}: {
  statement: StatementResponse | null;
  documents: DocumentResponse[];
}) {
  if (!statement) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Sentence Details</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Select a sentence or review item to inspect evidence quality, contradictions, and attorney-facing reasoning.
        </CardContent>
      </Card>
    );
  }

  const factorEntries = Object.entries(statement.quality_factors);

  return (
    <Card>
      <CardHeader className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>Sentence Details</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={statusVariant(statement.status)}>{statement.status}</Badge>
            <Badge variant={qualityVariant(statement.evidence_quality)}>{statement.evidence_quality} evidence</Badge>
          </div>
        </div>
        <p className="text-sm leading-7 text-foreground">{statement.text}</p>
        <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
          {statement.claim_reference ?? "Claim Review"} • latency {statement.validation_latency_ms.toFixed(1)} ms
        </p>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="rounded-2xl bg-slate-50/80 p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            {statement.status === "Supported" ? (
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
            ) : statement.status === "Conflicting" ? (
              <ShieldAlert className="h-4 w-4 text-sky-600" />
            ) : (
              <ShieldX className="h-4 w-4 text-amber-600" />
            )}
            Attorney-facing explanation
          </div>
          <p className="mt-2 text-sm leading-7 text-muted-foreground">{statement.reasoning}</p>
          {statement.evidence_summary ? (
            <p className="mt-3 text-sm font-medium text-foreground">{statement.evidence_summary}</p>
          ) : null}
          {statement.review_reason ? (
            <p className="mt-3 text-sm text-muted-foreground">{statement.review_reason}</p>
          ) : null}
          {statement.contradiction_summary ? (
            <p className="mt-3 text-sm text-sky-800">{statement.contradiction_summary}</p>
          ) : null}
        </div>

        <div className="rounded-2xl border border-border/70 bg-white/80 p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Scale className="h-4 w-4 text-slate-600" />
            Measurable quality factors
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {factorEntries.map(([key, value]) => (
              <div key={key} className="rounded-2xl border border-border/70 bg-slate-50/80 p-3">
                <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
                  {key.replaceAll("_", " ")}
                </p>
                <p className="mt-2 font-mono text-lg font-semibold">{(value * 100).toFixed(0)}%</p>
              </div>
            ))}
            <div className="rounded-2xl border border-border/70 bg-slate-50/80 p-3">
              <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">source diversity</p>
              <p className="mt-2 font-mono text-lg font-semibold">{statement.source_diversity}</p>
            </div>
          </div>
        </div>

        <Separator />

        <EvidenceCards
          evidence={statement.supporting_evidence}
          documents={documents}
          tone="supporting"
          title="Supporting evidence"
        />

        <Separator />

        <EvidenceCards
          evidence={statement.contradicting_evidence}
          documents={documents}
          tone="contradicting"
          title="Contradicting evidence"
        />

        {!statement.supporting_evidence.length && !statement.contradicting_evidence.length ? (
          <div className="flex items-center gap-2 rounded-2xl border border-dashed border-border p-4 text-sm text-muted-foreground">
            <FileSearch className="h-4 w-4" />
            No retained evidence was stored for this statement. It should remain in the attorney review queue.
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
