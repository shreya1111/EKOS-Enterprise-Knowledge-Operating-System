import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ProtectedRoute } from './components/ProtectedRoute';
import { Landing } from './pages/Landing';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { Dashboard } from './pages/Dashboard';
import { DocumentsPage } from './pages/Documents/DocumentsPage';
import { UploadPage } from './pages/Documents/UploadPage';
import { DocumentDetailsPage } from './pages/Documents/DocumentDetailsPage';
import { ProcessingQueuePage } from './pages/Documents/ProcessingQueuePage';
import { SearchPage } from './pages/Search/SearchPage';
import { ChatPage } from './pages/Chat/ChatPage';
import { KnowledgeGraphPage } from './pages/Graph/KnowledgeGraphPage';
import { AgentDashboardPage } from './pages/Agents/AgentDashboardPage';
// Phase 5: Workflow Automation & Enterprise Analytics
import { WorkflowListPage } from './pages/Workflows/WorkflowListPage';
import { WorkflowBuilderPage } from './pages/Workflows/WorkflowBuilderPage';
import { ExecutionMonitorPage } from './pages/Workflows/ExecutionMonitorPage';
import { AnalyticsDashboardPage } from './pages/Analytics/AnalyticsDashboardPage';
import { ApprovalCenterPage } from './pages/Approvals/ApprovalCenterPage';
import { NotificationCenterPage } from './pages/Notifications/NotificationCenterPage';
import { ReportsPage } from './pages/Reports/ReportsPage';
import { NotFound } from './pages/NotFound';
import { Forbidden } from './pages/Forbidden';
import { useAuthStore } from './stores/authStore';

function App() {
  const { isAuthenticated } = useAuthStore();

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={isAuthenticated ? <Navigate to="/dashboard" /> : <Landing />} />
        <Route path="/login" element={isAuthenticated ? <Navigate to="/dashboard" /> : <Login />} />
        <Route path="/register" element={isAuthenticated ? <Navigate to="/dashboard" /> : <Register />} />
        
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="/documents"
          element={
            <ProtectedRoute>
              <DocumentsPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/documents/upload"
          element={
            <ProtectedRoute>
              <UploadPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/documents/processing"
          element={
            <ProtectedRoute>
              <ProcessingQueuePage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/documents/:id"
          element={
            <ProtectedRoute>
              <DocumentDetailsPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/search"
          element={
            <ProtectedRoute>
              <SearchPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/chat"
          element={
            <ProtectedRoute>
              <ChatPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/knowledge-graph"
          element={
            <ProtectedRoute>
              <KnowledgeGraphPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/agents"
          element={
            <ProtectedRoute>
              <AgentDashboardPage />
            </ProtectedRoute>
          }
        />

        {/* Phase 5: Workflow Automation & Enterprise Analytics */}
        <Route
          path="/workflows"
          element={
            <ProtectedRoute>
              <WorkflowListPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/workflows/:id/builder"
          element={
            <ProtectedRoute>
              <WorkflowBuilderPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/executions"
          element={
            <ProtectedRoute>
              <ExecutionMonitorPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/analytics"
          element={
            <ProtectedRoute>
              <AnalyticsDashboardPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/approvals"
          element={
            <ProtectedRoute>
              <ApprovalCenterPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/notifications"
          element={
            <ProtectedRoute>
              <NotificationCenterPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/reports"
          element={
            <ProtectedRoute>
              <ReportsPage />
            </ProtectedRoute>
          }
        />

        {/* Placeholder routes for future features */}
        <Route
          path="/teams"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="/members"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="/organizations"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="/settings"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />
        
        <Route path="/403" element={<Forbidden />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
