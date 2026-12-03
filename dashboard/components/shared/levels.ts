import type { FailureLevel } from "@/lib/aggregate.ts";

export const LEVEL_TEXT: Record<FailureLevel, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  unrated: "Too few reports to rate",
};

export const LEVEL_ORDER: FailureLevel[] = ["low", "medium", "high", "unrated"];
