"use client";

import { create } from "zustand";

interface ReportUIState {
  selectedStatementId: string | null;
  setSelectedStatementId: (statementId: string | null) => void;
}

export const useReportUIStore = create<ReportUIState>((set) => ({
  selectedStatementId: null,
  setSelectedStatementId: (selectedStatementId) => set({ selectedStatementId })
}));
