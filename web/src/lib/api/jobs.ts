"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./client";
import type { JobsOverview } from "./types";

/** Read again this often: a missed slot shows up within a minute without a reload. */
export const JOBS_POLL_MS = 60_000;
export const jobsQueryKey = ["jobs"] as const;

export function useJobs(enabled = true) {
  return useQuery({
    queryKey: jobsQueryKey,
    enabled,
    queryFn: ({ signal }) => apiFetch<JobsOverview>("/api/jobs", { signal }),
    refetchInterval: JOBS_POLL_MS,
    refetchIntervalInBackground: false,
  });
}
