import { UploadWorkspace } from "@/components/upload-workspace";

export default function HomePage() {
  return (
    <main className="page-frame min-h-screen px-5 py-8 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-7xl space-y-8">
        <section className="rounded-[2rem] border border-border/70 bg-white/75 px-6 py-8 shadow-panel backdrop-blur-sm sm:px-8">
          <p className="text-xs uppercase tracking-[0.24em] text-muted-foreground">Stilta | Evidence Validation</p>
          <div className="mt-4 max-w-4xl space-y-4">
            <h1 className="text-4xl font-semibold tracking-tight text-foreground sm:text-5xl">
              Validate every generated statement before it reaches attorney review.
            </h1>
            <p className="max-w-3xl text-base leading-8 text-muted-foreground sm:text-lg">
              Evidence Validation links each AI-generated sentence back to source material, reranks evidence for precision, searches for contradiction, and turns review into a targeted workflow instead of a manual scavenger hunt.
            </p>
          </div>
        </section>

        <UploadWorkspace />
      </div>
    </main>
  );
}
