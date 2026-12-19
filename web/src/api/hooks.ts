import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./client";

export const POLL_MS = 3000;

export function useProjects() {
  return useQuery({
    queryKey: ["projects"],
    queryFn: async () => unwrap(await api.GET("/api/v1/projects")),
  });
}

export function useVersions(projectId: string | undefined, poll = false) {
  return useQuery({
    queryKey: ["versions", projectId],
    enabled: !!projectId,
    refetchInterval: poll ? POLL_MS : false,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/projects/{project_id}/versions", {
          params: { path: { project_id: projectId! } },
        }),
      ),
  });
}

export function useFunctions() {
  return useQuery({
    queryKey: ["functions"],
    queryFn: async () => unwrap(await api.GET("/api/v1/functions")),
  });
}

export function useSchedules() {
  return useQuery({
    queryKey: ["schedules"],
    refetchInterval: POLL_MS,
    queryFn: async () => unwrap(await api.GET("/api/v1/schedules")),
  });
}
