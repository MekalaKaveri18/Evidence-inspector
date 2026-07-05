import { Skeleton } from "@/components/ui/skeleton";

export default function Loading() {
  return (
    <main className="page-frame min-h-screen px-5 py-8 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-7xl space-y-6">
        <Skeleton className="h-44" />
        <div className="grid gap-6 lg:grid-cols-[1.45fr_0.95fr]">
          <Skeleton className="min-h-[40rem]" />
          <div className="space-y-6">
            <Skeleton className="h-64" />
            <Skeleton className="h-80" />
          </div>
        </div>
      </div>
    </main>
  );
}
