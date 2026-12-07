import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { ToastContainer } from './components/ToastContainer';
import { LoginPage } from './pages/LoginPage';
import { TaskListPage } from './pages/TaskListPage';
import { MapEditorPage } from './pages/MapEditorPage';
import { MapTaskPickerPage } from './pages/MapTaskPickerPage';
import { ReviewQueuePage } from './pages/ReviewQueuePage';
import { ReviewWorkspacePage } from './pages/ReviewWorkspacePage';
import { AreaStatsPage } from './pages/AreaStatsPage';
import { TaskPipelinePage } from './pages/TaskPipelinePage';
import { AdminArchivePage } from './pages/AdminArchivePage';
import { AdminSettingsPage } from './pages/AdminSettingsPage';
import { PhaseTwoPlaceholderPage } from './pages/PhaseTwoPlaceholderPage';
import { useAuthStore } from './stores/authStore';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function RequireAuth({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return <>{children}</>;
}

function RequireSurveyor({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  if (user.role === 'admin') {
    return <Navigate to="/archive" replace />;
  }
  if (user.role === 'reviewer') {
    return <Navigate to="/reviews" replace />;
  }
  return <>{children}</>;
}

function RequireReviewer({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  if (user.role === 'admin') {
    return <Navigate to="/archive" replace />;
  }
  if (user.role === 'surveyor') {
    return <Navigate to="/tasks" replace />;
  }
  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  if (user.role === 'reviewer') {
    return <Navigate to="/reviews" replace />;
  }
  if (user.role === 'surveyor') {
    return <Navigate to="/tasks" replace />;
  }
  return <>{children}</>;
}

function MapEditRouteGuard() {
  const user = useAuthStore((s) => s.user);
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  const match = location.pathname.match(/^\/tasks\/([^/]+)\/edit$/);
  if (user.role === 'reviewer') {
    return <Navigate to={match ? `/reviews/${match[1]}` : '/reviews'} replace />;
  }
  if (user.role === 'admin') {
    return <Navigate to={match ? `/archive/${match[1]}` : '/archive'} replace />;
  }
  return <MapEditorPage />;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* App Landing / Home Page: Dedicated Login & Identity Entry */}
          <Route path="/" element={<LoginPage />} />
          <Route path="/login" element={<LoginPage />} />

          {/* Dedicated Reviewer Audit Workbench & Map QC Console */}
          <Route
            path="/reviews"
            element={
              <RequireReviewer>
                <AppShell>
                  <ReviewQueuePage />
                </AppShell>
              </RequireReviewer>
            }
          />
          <Route
            path="/reviews/:id"
            element={
              <RequireReviewer>
                <ReviewWorkspacePage />
              </RequireReviewer>
            }
          />

          {/* Dedicated Admin Final Deliverables Archive & Read-Only Deliverable Map */}
          <Route
            path="/archive"
            element={
              <RequireAdmin>
                <AppShell>
                  <AdminArchivePage />
                </AppShell>
              </RequireAdmin>
            }
          />
          <Route
            path="/archive/:id"
            element={
              <RequireAdmin>
                <ReviewWorkspacePage mode="deliverable" />
              </RequireAdmin>
            }
          />

          {/* Surveyor Task List */}
          <Route
            path="/tasks"
            element={
              <RequireSurveyor>
                <AppShell>
                  <TaskListPage />
                </AppShell>
              </RequireSurveyor>
            }
          />

          {/* Surveyor Map Editor (Reviewers route to /reviews/:id, Admins route to /archive/:id) */}
          <Route
            path="/maps"
            element={
              <RequireAuth>
                <AppShell>
                  <MapTaskPickerPage />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route path="/tasks/:id/edit" element={<MapEditRouteGuard />} />

          {/* Batch Aerial Imagery Upload & Model Inference Pipeline */}
          <Route
            path="/tasks/:id"
            element={
              <RequireAuth>
                <AppShell>
                  <TaskPipelinePage />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/tasks/:id/upload"
            element={
              <RequireAuth>
                <AppShell>
                  <TaskPipelinePage />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/stats"
            element={
              <RequireAuth>
                <AppShell>
                  <AreaStatsPage />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/tasks/:id/stats"
            element={
              <RequireAuth>
                <AppShell>
                  <AreaStatsPage />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/tasks/:id/versions"
            element={
              <RequireAuth>
                <AppShell>
                  <PhaseTwoPlaceholderPage
                    code="P7 · /tasks/:id/versions"
                    title="版本对比与回退"
                    description="支持双版本时间线、差异高亮与版本回退。"
                  />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/tasks/:id/report"
            element={
              <RequireAuth>
                <AppShell>
                  <PhaseTwoPlaceholderPage
                    code="P8 · /tasks/:id/report"
                    title="报告预览"
                    description="支持地图快照、分类面积汇总与 PDF 调查报告生成。"
                  />
                </AppShell>
              </RequireAuth>
            }
          />
          <Route
            path="/settings"
            element={
              <RequireAdmin>
                <AppShell>
                  <AdminSettingsPage />
                </AppShell>
              </RequireAdmin>
            }
          />

          {/* P10 404 */}
          <Route
            path="*"
            element={
              <AppShell>
                <PhaseTwoPlaceholderPage
                  code="404"
                  title="页面不存在"
                  description="未匹配到对应路径，请返回登录页或调查任务列表。"
                />
              </AppShell>
            }
          />
        </Routes>
        <ToastContainer />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
