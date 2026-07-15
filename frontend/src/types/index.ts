export interface TestCase {
  id: string
  name: string
  description: string
  test_type?: string
  method: string
  url: string
  headers: Record<string, string>
  body?: Record<string, unknown>
  expected_status: number
  expected_response_contains?: string
  timeout?: number
  python_code?: string
}

export interface TestResult {
  test_case_id: string
  test_case_name: string
  status: 'pending' | 'running' | 'passed' | 'failed' | 'error'
  duration_ms: number
  actual_status?: number
  actual_response?: string
  error_message?: string
  error_trace?: string
  executed_at?: string
}

export interface TestRun {
  id: string
  name: string
  status: 'pending' | 'running' | 'passed' | 'failed' | 'error'
  started_at?: string
  finished_at?: string
  total: number
  passed: number
  failed: number
  error: number
  pass_rate: number
  results: TestResult[]
  error_logs: ErrorLog[]
}

export interface ErrorLog {
  test_case_id: string
  test_case_name: string
  status: string
  error_message?: string
  error_trace?: string
  executed_at?: string
}

export interface ReportSummary {
  run_id: string
  run_name: string
  total_tests: number
  passed: number
  failed: number
  errors: number
  pass_rate: number
  duration_seconds: number
  generated_at: string
}

export interface ErrorDetail {
  test_case_id: string
  test_case_name: string
  error_type: string
  error_message: string
  stack_trace?: string
}

export interface Report {
  id: string
  summary: ReportSummary
  error_details: ErrorDetail[]
  recommendations: string[]
  is_100_percent_pass: boolean
  ready_for_approval: boolean
}

export interface ApprovalResponse {
  id: string
  run_id: string
  report_id?: string
  status: 'pending' | 'approved' | 'rejected'
  approver: string
  comments: string
  approved_at?: string
  pipeline_stage: string
}

export interface Document {
  id: string
  doc_type: 'dev_manual' | 'user_guide' | 'test_report'
  title: string
  version: string
  content: string
  generated_at: string
}

export interface APIResponse<T = unknown> {
  success: boolean
  message: string
  data: T
  timestamp: string
}

export interface AgentInfo {
  framework: string
  model: string
  pipeline: string
}

export interface PipelineStatus {
  current_stage: string
  agent?: AgentInfo
  stages: PipelineStage[]
  runs_count: number
  reports_count: number
  docs_count: number
}

export interface PipelineStage {
  name: string
  label: string
  status: 'completed' | 'running' | 'pending'
}

// ======================== 需求文档 ========================

export interface RequirementDocument {
  id: string
  title: string
  filename: string
  content: string
  summary: string
  uploaded_at: string
  source: string
  status: string
}

// ======================== 测试计划 ========================

export type TestPhase = 'unit' | 'integration' | 'system' | 'acceptance'
export type Priority = 'P0' | 'P1' | 'P2' | 'P3' | 'P4'

export interface TestPlan {
  id: string
  title: string
  version: string
  content: string
  test_scope: string
  test_strategy: string
  constraints: string
  requirement_ids: string[]
  source_file_ids: string[]
  generated_at: string
  status: string
}

export interface TestPlanGenerateRequest {
  requirement_ids: string[]
  source_file_ids: string[]
  constraints: string
  test_scope: string
  test_strategy: string
  target_env: string
}

// ======================== 结构化测试用例 ========================

export interface StructuredTestCase {
  id: string
  case_number: string
  test_phase: TestPhase
  case_title: string
  module: string
  priority: Priority
  preconditions: string
  test_steps: string
  test_data: string
  expected_result: string
  test_type: string
  method: string
  url: string
  headers: Record<string, string>
  body?: Record<string, unknown>
  expected_status: number
  python_code?: string
  source: string
  created_at: string
}

export interface StructuredTestCaseCreate {
  case_number: string
  test_phase: TestPhase
  case_title: string
  module: string
  priority: Priority
  preconditions: string
  test_steps: string
  test_data: string
  expected_result: string
  test_type: string
  method: string
  url: string
  headers: Record<string, string>
  body?: Record<string, unknown>
  expected_status: number
  python_code?: string
}

export interface TestCaseDesignResult {
  cases: StructuredTestCase[]
  rule_count: number
  llm_count: number
  total: number
  thinking: string
}

// ======================== 测试执行 ========================

export interface TestExecutionResult {
  case_id: string
  case_number: string
  case_title: string
  test_phase: TestPhase
  status: 'pending' | 'running' | 'passed' | 'failed' | 'error'
  duration_ms: number
  actual_status?: number
  actual_response?: string
  error_message?: string
  executed_at?: string
}

export interface TestExecutionLog {
  timestamp: string
  phase: TestPhase
  case_id: string
  case_number: string
  case_title: string
  message: string
  level: string
}

export interface TestExecutionRun {
  id: string
  status: string
  started_at?: string
  finished_at?: string
  phases_completed: TestPhase[]
  current_phase?: TestPhase
  total: number
  passed: number
  failed: number
  error: number
  pass_rate: number
  results: TestExecutionResult[]
  logs: TestExecutionLog[]
}

// ======================== 缺陷管理 ========================

export type DefectSeverity = 'critical' | 'major' | 'minor' | 'trivial'

export interface TestDefect {
  id: string
  case_id: string
  case_number: string
  case_title: string
  test_phase: TestPhase
  severity: DefectSeverity
  description: string
  actual_result: string
  expected_result: string
  steps_to_reproduce: string
  source_file: string
  status: string
  detected_at: string
}

export interface DefectReport {
  id: string
  execution_run_id: string
  title: string
  summary: string
  total_defects: number
  critical_count: number
  major_count: number
  minor_count: number
  trivial_count: number
  defects: TestDefect[]
  generated_at: string
  content: string
}

// ======================== 综合测试报告 ========================

export interface ComprehensiveReport {
  id: string
  title: string
  version: string
  requirement_ids: string[]
  source_file_ids: string[]
  test_plan_id: string
  test_case_design_ids: string[]
  execution_run_ids: string[]
  defect_report_id: string
  content: string
  summary: string
  generated_at: string
  status: string
}
