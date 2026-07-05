"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { StatementResponse } from "@/types";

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

export function AnalysisSentenceList({
  paragraphs,
  statements,
  selectedStatementId,
  onSelect
}: {
  paragraphs: string[];
  statements: StatementResponse[];
  selectedStatementId: string | null;
  onSelect: (statementId: string) => void;
}) {
  const statementsByParagraph = new Map<number, StatementResponse[]>();
  for (const statement of statements) {
    const list = statementsByParagraph.get(statement.paragraph_index) ?? [];
    list.push(statement);
    statementsByParagraph.set(statement.paragraph_index, list);
  }

  return (
    <Card className="min-h-[44rem]">
      <CardHeader>
        <CardTitle>Patent Analysis</CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        {paragraphs.map((paragraph, index) => {
          const paragraphStatements = statementsByParagraph.get(index) ?? [];
          return (
            <section
              key={`${index}-${paragraph.slice(0, 24)}`}
              className="space-y-3 rounded-2xl border border-border/70 bg-white/75 p-5 transition hover:border-primary/20"
            >
              <div className="flex items-center justify-between">
                <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Paragraph {index + 1}</p>
                <p className="font-mono text-xs text-muted-foreground">{paragraphStatements.length} statements</p>
              </div>
              <p className="text-sm leading-7 text-muted-foreground">{paragraph}</p>
              <div className="space-y-2">
                {paragraphStatements.map((statement) => (
                  <button
                    key={statement.id}
                    className={cn(
                      "flex w-full items-start justify-between gap-3 rounded-2xl border p-4 text-left transition",
                      statement.id === selectedStatementId
                        ? "border-primary bg-primary/5"
                        : "border-border/70 bg-slate-50/70 hover:bg-accent/60"
                    )}
                    onClick={() => onSelect(statement.id)}
                    type="button"
                  >
                    <div className="space-y-2">
                      <p className="text-sm font-medium text-foreground">{statement.text}</p>
                      <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
                        {statement.claim_reference ?? "Claim Review"} • source diversity {statement.source_diversity}
                      </p>
                    </div>
                    <div className="flex flex-col items-end gap-2">
                      <Badge variant={statusVariant(statement.status)}>{statement.status}</Badge>
                      <Badge variant={qualityVariant(statement.evidence_quality)}>
                        {statement.evidence_quality}
                      </Badge>
                    </div>
                  </button>
                ))}
              </div>
            </section>
          );
        })}
      </CardContent>
    </Card>
  );
}
