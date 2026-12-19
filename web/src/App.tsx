import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { useApiKey } from "./lib/auth";
import { ExecutionDetailPage } from "./pages/ExecutionDetailPage";
import { ExecutionsPage } from "./pages/ExecutionsPage";
import { FunctionsPage } from "./pages/FunctionsPage";
import { LoginPage } from "./pages/LoginPage";
import { MeshPage } from "./pages/MeshPage";
import { ProjectDetailPage } from "./pages/ProjectDetailPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { SchedulesPage } from "./pages/SchedulesPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  const key = useApiKey();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!key) queryClient.clear();
  }, [key, queryClient]);

  if (!key) return <LoginPage />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/executions" replace />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="mesh" element={<MeshPage />} />
        <Route path="functions" element={<FunctionsPage />} />
        <Route path="schedules" element={<SchedulesPage />} />
        <Route path="executions" element={<ExecutionsPage />} />
        <Route path="executions/:executionId" element={<ExecutionDetailPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/executions" replace />} />
      </Route>
    </Routes>
  );
}
