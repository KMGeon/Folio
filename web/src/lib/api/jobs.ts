"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { apiFetch } from "./client";
import type { JobsOverview, JobTimeline, JobTimelineSpan } from "./types";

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

/** Every slot of every job over the last day or week. The picture of the other span stays up while this one loads. */
export function useJobTimeline(span: JobTimelineSpan) {
  return useQuery({
    queryKey: [...jobsQueryKey, "timeline", span] as const,
    queryFn: ({ signal }) => apiFetch<JobTimeline>(`/api/jobs/timeline?span=${span}`, { signal }),
    refetchInterval: JOBS_POLL_MS,
    refetchIntervalInBackground: false,
    placeholderData: keepPreviousData,
  });
}
