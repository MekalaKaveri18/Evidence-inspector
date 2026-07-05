"use client";

import { useQuery } from "@tanstack/react-query";

import { getDebug, getReport } from "@/lib/api";

export function useReport(reportId: string) {
  return useQuery({
    queryKey: ["report", reportId],
    queryFn: () => getReport(reportId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "processing" || status === "uploaded" ? 2500 : false;
    }
  });
}

export function useDebugReport(reportId: string) {
  return useQuery({
    queryKey: ["debug", reportId],
    queryFn: () => getDebug(reportId)
  });
}
