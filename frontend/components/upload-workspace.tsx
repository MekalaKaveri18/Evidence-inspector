"use client";
import { startTransition, useState } from "react";
import { useRouter } from "next/navigation";
import { FileText, Scale, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { uploadDocuments, startAnalysis } from "@/lib/api";

const guidance = [
  {
    title: "Upload two source documents",
    body: "One patent PDF and one product document PDF. Plain text and markdown are also accepted for local demos.",
    icon: FileText
  },
  {
    title: "Generate a draft analysis",
    body: "The backend compares claims to product evidence, atomizes the narrative into independently reviewable statements, then validates each one through hybrid retrieval and contradiction search.",
    icon: Scale
  },
  {
    title: "Review only what needs attention",
    body: "Unsupported, weak, conflicting, and low-diversity sentences are elevated into a risk-ranked queue so attorneys can audit quickly.",
    icon: ShieldCheck
  }
];

export function UploadWorkspace() {
  const router = useRouter();
  const [patentFile, setPatentFile] = useState<File | null>(null);
  const [productFile, setProductFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!patentFile || !productFile) {
      setError("Select both the patent file and the product documentation file.");
      return;
    }

    setBusy(true);
    setError(null);

    try {
      const upload = await uploadDocuments(patentFile, productFile);
      await startAnalysis(upload.bundle_id, true);
      startTransition(() => {
        router.push(`/report/${upload.bundle_id}`);
      });
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
      <Card className="overflow-hidden">
        <CardHeader className="border-b border-border/70 bg-white/70 pb-5">
          <CardTitle className="text-2xl">Start a validation run</CardTitle>
          <CardDescription>
            This workflow is optimized for trusted attorney review, not raw model output. Upload both documents to generate a hybrid-retrieval validation report and risk-ranked review queue.
          </CardDescription>
        </CardHeader>
        <CardContent className="p-6">
          <form className="space-y-5" onSubmit={handleSubmit}>
            <label className="block space-y-2">
              <span className="text-sm font-semibold text-foreground">Patent file</span>
              <input
                accept=".pdf,.txt,.md"
                className="block w-full rounded-2xl border border-dashed border-border bg-white/80 p-4 text-sm text-muted-foreground file:mr-4 file:rounded-xl file:border-0 file:bg-primary file:px-4 file:py-2 file:text-sm file:font-semibold file:text-primary-foreground"
                onChange={(event) => setPatentFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-semibold text-foreground">Product documentation file</span>
              <input
                accept=".pdf,.txt,.md"
                className="block w-full rounded-2xl border border-dashed border-border bg-white/80 p-4 text-sm text-muted-foreground file:mr-4 file:rounded-xl file:border-0 file:bg-primary file:px-4 file:py-2 file:text-sm file:font-semibold file:text-primary-foreground"
                onChange={(event) => setProductFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>

            {error ? <p className="rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p> : null}

            <div className="flex flex-wrap items-center gap-3">
              <Button disabled={busy} size="lg" type="submit">
                {busy ? "Preparing analysis..." : "Generate Evidence Validation"}
              </Button>
              <p className="text-sm text-muted-foreground">Mock analysis mode remains available for local development when API credentials are missing.</p>
            </div>
          </form>
        </CardContent>
      </Card>

      <div className="space-y-6">
        {guidance.map((item, index) => {
          const Icon = item.icon;
          return (
            <Card key={item.title} className="bg-white/80">
              <CardContent className="flex items-start gap-4 px-6 py-6">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
                  <Icon className="h-5 w-5" />
                </div>
                <div className="space-y-2">
                  <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Step {index + 1}</p>
                  <h3 className="text-lg font-semibold">{item.title}</h3>
                  <p className="text-sm leading-7 text-muted-foreground">{item.body}</p>
                </div>
              </CardContent>
            </Card>
          );
        })}

        <Card className="bg-slate-950 text-slate-50">
          <CardContent className="space-y-3 px-6 py-6">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-400">Demo assets</p>
            <p className="text-sm leading-7 text-slate-200">
              Sample patent and product files live in the repo&apos;s <span className="font-mono">sample_data/</span> folder for quick local testing.
            </p>
            <p className="text-sm font-semibold text-slate-100">Debug mode ships separately from the attorney workflow.</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
