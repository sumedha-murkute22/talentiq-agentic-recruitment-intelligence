import React, { useEffect, useState } from 'react';
import { api } from './api/client';
import { Layout, PageId } from './components/Layout';
import { LoadingState } from './components/UI';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AuthScreen } from './pages/AuthPages';
import { CandidateProfilePage, CandidatesPage, ResumeUploadPage } from './pages/CandidatesPages';
import { DashboardPage } from './pages/DashboardPage';
import {
  ApprovalsPage,
  AuditLogsPage,
  EvaluationsPage,
  MCPIntegrationsPage,
  MonitoringPage,
  SettingsPage,
} from './pages/GovernancePages';
import {
  AssessmentsPage,
  KnowledgeBasePage,
  SemanticSearchPage,
  WorkflowsPage,
} from './pages/IntelligencePages';
import { JobsPage, ProjectsPage } from './pages/ProjectsJobsPages';

function WorkspaceApp() {
  const { user, loading } = useAuth();
  const [page, setPage] = useState<PageId>('dashboard');
  const [selectedCandidateId, setSelectedCandidateId] = useState<string>('');
  const [pendingApprovals, setPendingApprovals] = useState<number>(0);
  const [llmMode, setLlmMode] = useState<string>('unconfigured');

  const refreshMeta = () => {
    if (!user) return;
    api
      .get('/api/dashboard/summary')
      .then((s) => {
        setPendingApprovals(s?.kpis?.pending_approvals ?? 0);
        setLlmMode(s?.ai_usage?.llm_mode ?? 'unconfigured');
      })
      .catch(() => {});
  };

  useEffect(() => {
    refreshMeta();
  }, [user?.org_id]);

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <LoadingState label="Initializing TalentIQ workspace…" />
      </div>
    );
  }

  if (!user) return <AuthScreen />;

  const openCandidate = (id: string) => {
    setSelectedCandidateId(id);
    setPage('candidate-profile');
  };

  return (
    <Layout
      activePage={page}
      onNavigate={setPage}
      pendingApprovals={pendingApprovals}
      llmMode={llmMode}
    >
      {page === 'dashboard' && (
        <DashboardPage
          onNavigate={setPage}
          onSummaryLoaded={(s) => {
            setPendingApprovals(s?.kpis?.pending_approvals ?? 0);
            setLlmMode(s?.ai_usage?.llm_mode ?? 'unconfigured');
          }}
        />
      )}
      {page === 'projects' && <ProjectsPage />}
      {page === 'jobs' && <JobsPage />}
      {page === 'candidates' && (
        <CandidatesPage onSelectCandidate={openCandidate} onNavigate={setPage} />
      )}
      {page === 'upload' && <ResumeUploadPage onSelectCandidate={openCandidate} />}
      {page === 'candidate-profile' && selectedCandidateId && (
        <CandidateProfilePage
          candidateId={selectedCandidateId}
          onBack={() => setPage('candidates')}
          onNavigate={setPage}
        />
      )}
      {page === 'assessments' && <AssessmentsPage />}
      {page === 'knowledge' && <KnowledgeBasePage />}
      {page === 'search' && <SemanticSearchPage />}
      {page === 'workflows' && <WorkflowsPage />}
      {page === 'mcp' && <MCPIntegrationsPage />}
      {page === 'approvals' && <ApprovalsPage onChanged={refreshMeta} />}
      {page === 'evaluations' && <EvaluationsPage />}
      {page === 'monitoring' && <MonitoringPage />}
      {page === 'audit' && <AuditLogsPage />}
      {page === 'settings' && <SettingsPage />}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <WorkspaceApp />
    </AuthProvider>
  );
}
