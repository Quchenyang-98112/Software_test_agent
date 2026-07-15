import type { TestCaseResult } from '../types'

export default function TestCaseCard({ result }: { result: TestCaseResult }) {
  const statusMap = {
    passed: 'success',
    failed: 'danger',
    error: 'warning',
  } as const

  return (
    <div className={`test-case-card ${statusMap[result.status] || ''}`}>
      <div className="test-case-header">
        <code className="test-case-id">{result.test_case_id}</code>
        <span className={`test-case-status ${result.status}`}>
          {result.status === 'passed' ? '通过' : result.status === 'failed' ? '失败' : '异常'}
        </span>
      </div>
      <div className="test-case-name">{result.test_case_name}</div>
      <div className="test-case-meta">
        <span>{result.duration_ms}ms</span>
        <span>状态码: {result.actual_status ?? '-'}</span>
      </div>
      {result.error_message && (
        <div className="test-case-error">{result.error_message}</div>
      )}
    </div>
  )
}
