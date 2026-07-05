"use client";

import { useDeferredValue, useState } from "react";
import { AlertOctagon, ArrowUpRight, Search } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { ReviewQueueItem } from "@/types";

function statusVariant(status: ReviewQueueItem["status"]) {
  if (status === "Supported") return "success";
  if (status === "Weak Evidence") return "warning";
  if (status === "Conflicting") return "review";
  return "destructive";
}

function riskVariant(level: ReviewQueueItem["risk_level"]) {
  if (level === "Critical") return "destructive";
  if (level === "High") return "review";
  if (level === "Medium") return "warning";
  return "neutral";
}

export function ReviewQueue({
  items,
  selectedStatementId,
  onSelect
}: {
  items: ReviewQueueItem[];
  selectedStatementId: string | null;
  onSelect: (statementId: string) => void;
}) {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const filteredItems = items.filter((item) => {
    const term = deferredSearch.toLowerCase();
    return !term || item.claim_reference.toLowerCase().includes(term) || item.statement.toLowerCase().includes(term);
  });

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-border/70 pb-4">
        <CardTitle>Review Queue</CardTitle>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Filter by claim or sentence"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
      </CardHeader>
      <CardContent className="max-h-[30rem] space-y-3 overflow-y-auto pt-5">
        {filteredItems.length ? (
          filteredItems.map((item) => (
            <button
              key={item.statement_id}
              className={cn(
                "flex w-full flex-col gap-3 rounded-2xl border p-4 text-left transition",
                item.statement_id === selectedStatementId
                  ? "border-primary bg-primary/5"
                  : "border-border/70 bg-white/70 hover:border-primary/40 hover:bg-accent/60"
              )}
              onClick={() => onSelect(item.statement_id)}
              type="button"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1">
                  <p className="font-semibold text-foreground">{item.claim_reference}</p>
                  <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">
                    Priority {item.priority} • source diversity {item.source_diversity}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={riskVariant(item.risk_level)}>{item.risk_level}</Badge>
                  <ArrowUpRight className="h-4 w-4 text-muted-foreground" />
                </div>
              </div>

              <p className="text-sm text-foreground/90">{item.statement}</p>

              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={statusVariant(item.status)}>{item.status}</Badge>
                <Badge variant="neutral">{item.evidence_quality} evidence</Badge>
                {item.risk_level === "Critical" ? <AlertOctagon className="h-4 w-4 text-rose-600" /> : null}
              </div>

              <p className="text-sm text-muted-foreground">{item.reason}</p>
            </button>
          ))
        ) : (
          <div className="rounded-2xl border border-dashed border-border p-5 text-sm text-muted-foreground">
            No review items match that filter.
          </div>
        )}
      </CardContent>
    </Card>
  );
}
