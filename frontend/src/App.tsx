import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import TestReportPage from './pages/TestReport'
import ApprovalPage from './pages/Approval'
import DocumentsPage from './pages/Documents'
import RequirementsPage from './pages/Requirements'
import TestPlanPage from './pages/TestPlan'
import TestCaseDesignPage from './pages/TestCaseDesign'
import TestExecutionPage from './pages/TestExecution'
import DefectManagementPage from './pages/DefectManagement'
import ComprehensiveReportPage from './pages/ComprehensiveReport'

export default function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/requirements" element={<RequirementsPage />} />
          <Route path="/test-plan" element={<TestPlanPage />} />
          <Route path="/test-case-design" element={<TestCaseDesignPage />} />
          <Route path="/test-execution" element={<TestExecutionPage />} />
          <Route path="/defects" element={<DefectManagementPage />} />
          <Route path="/comprehensive-report" element={<ComprehensiveReportPage />} />
          <Route path="/reports" element={<TestReportPage />} />
          <Route path="/approval" element={<ApprovalPage />} />
          <Route path="/docs" element={<DocumentsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}

