import Link from "next/link";

import { DebugShell } from "@/components/debug-shell";

export default async function DebugPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <main className="page-frame min-h-screen px-5 py-8 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex items-center justify-between rounded-[2rem] border border-border/70 bg-white/75 px-6 py-5 shadow-panel">
          <div>
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">Engineer route</p>
            <h1 className="text-3xl font-semibold tracking-tight">Debug Mode</h1>
          </div>
          <Link className="text-sm font-semibold text-primary" href={`/report/${id}`}>
            Return to attorney review
          </Link>
        </div>
        <DebugShell reportId={id} />
      </div>
    </main>
  );
}
