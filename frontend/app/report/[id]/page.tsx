import { ReportShell } from "@/components/report-shell";

export default async function ReportPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <main className="page-frame min-h-screen px-5 py-8 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-7xl">
        <ReportShell reportId={id} />
      </div>
    </main>
  );
}
