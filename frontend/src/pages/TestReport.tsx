import { useState, useEffect } from 'react'
import { api } from '../services/api'
import StatusBadge from '../components/StatusBadge'
import type { Report, TestRun } from '../types'

/** 通用文件下载工具 */
function downloadFile(filename: string, content: string, mimeType: string = 'text/plain;charset=utf-8') {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

/** 将报告数据转换为 Markdown */
function reportToMarkdown(report: Report): string {
  const s = report.summary
  const lines = [
    `# ${s.run_name} — 测试验收报告`,
    '',
    `| 指标 | 数值 |`,
    `|------|------|`,
    `| 总用例数 | ${s.total_tests} |`,
    `| 通过 | ${s.passed} |`,
    `| 失败 | ${s.failed} |`,
    `| 异常 | ${s.errors} |`,
    `| 通过率 | ${s.pass_rate}% |`,
    `| 耗时 | ${s.duration_seconds}s |`,
    `| 生成时间 | ${new Date(s.generated_at).toLocaleString('zh-CN')} |`,
    '',
  ]
  if (report.error_details.length > 0) {
    lines.push('## 异常详情', '')
    report.error_details.forEach((err, i) => {
      lines.push(`### ${i + 1}. ${err.test_case_name} \`${err.test_case_id}\``)
      lines.push(`- **类型**: ${err.error_type}`)
      lines.push(`- **信息**: ${err.error_message}`)
      if (err.stack_trace) lines.push(`- **堆栈**: \`\`\`\n${err.stack_trace}\n\`\`\``)
      lines.push('')
    })
  }
  if (report.recommendations.length > 0) {
    lines.push('## AI 分析建议', '')
    report.recommendations.forEach(r => lines.push(`- ${r}`))
    lines.push('')
  }
  lines.push('---')
  lines.push(`*报告ID: ${report.id}*`)
  return lines.join('\n')
}

/** 将测试执行记录转换为 Markdown */
function testRunToMarkdown(run: TestRun): string {
  const lines = [
    `# ${run.name} — 测试执行记录`,
    '',
    `| 指标 | 数值 |`,
    `|------|------|`,
    `| 总用例 | ${run.total} |`,
    `| 通过 | ${run.passed} |`,
    `| 失败 | ${run.failed} |`,
    `| 异常 | ${run.error} |`,
    `| 通过率 | ${run.pass_rate}% |`,
    '',
    '## 各用例执行结果',
    '',
    '| 用例ID | 用例名称 | 状态 | 耗时 | 状态码 | 错误信息 |',
    '|--------|---------|------|------|--------|---------|',
    ...run.results.map(r =>
      `| \`${r.test_case_id}\` | ${r.test_case_name} | ${r.status} | ${r.duration_ms}ms | ${r.actual_status ?? '-'} | ${r.error_message || '-'} |`
    ),
    '',
    '---',
    `*执行ID: ${run.id}*`,
  ]
  return lines.join('\n')
}

export default function TestReportPage() {
  const [reports, setReports] = useState<Report[]>([])
  const [testRuns, setTestRuns] = useState<TestRun[]>([])
  const [selectedReport, setSelectedReport] = useState<Report | null>(null)
  const [selectedRun, setSelectedRun] = useState<TestRun | null>(null)
  const [activeTab, setActiveTab] = useState<'reports' | 'runs'>('reports')
  const [loading, setLoading] = useState(false)
  const [searchKeyword, setSearchKeyword] = useState('')
  const [editingReportId, setEditingReportId] = useState<string | null>(null)
  const [editName, setEditName] = useState('')

  const fetchData = async () => {
    try {
      const [reportsRes, runsRes] = await Promise.all([
        api.listReports(),
        api.listTestRuns(),
      ])
      setReports(reportsRes.data?.reports || [])
      setTestRuns(runsRes.data?.runs || [])
    } catch (e) {
      console.error(e)
    }
  }

  useEffect(() => {
    fetchData()
  }, [])

  const viewReport = async (report: Report) => {
    setLoading(true)
    try {
      const res = await api.getReport(report.id)
      setSelectedReport(res.data)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const viewRun = async (runId: string) => {
    setLoading(true)
    try {
      const res = await api.getTestRun(runId)
      setSelectedRun(res.data)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteReport = async (reportId: string, e: React.MouseEvent) => {
    e.stopPropagation()
    if (!window.confirm('确定要删除这份报告吗？此操作不可恢复。')) return
    try {
      await api.deleteReport(reportId)
      setReports(prev => prev.filter(r => r.id !== reportId))
      if (selectedReport?.id === reportId) setSelectedReport(null)
    } catch (e) {
      console.error('删除报告失败:', e)
      alert('删除报告失败')
    }
  }

  const startRename = (report: Report, e: React.MouseEvent) => {
    e.stopPropagation()
    setEditingReportId(report.id)
    setEditName(report.summary.run_name)
  }

  const cancelRename = (e: React.MouseEvent) => {
    e.stopPropagation()
    setEditingReportId(null)
    setEditName('')
  }

  const confirmRename = async (reportId: string, e: React.MouseEvent) => {
    e.stopPropagation()
    const trimmed = editName.trim()
    if (!trimmed || trimmed.length > 200) {
      alert('报告名称不能为空且不超过200字符')
      return
    }
    try {
      const res = await api.renameReport(reportId, trimmed)
      const updated = res.data
      setReports(prev => prev.map(r => r.id === reportId ? updated : r))
      if (selectedReport?.id === reportId) {
        setSelectedReport(updated)
      }
      setEditingReportId(null)
      setEditName('')
    } catch (e) {
      console.error('重命名失败:', e)
      alert('重命名失败')
    }
  }

  const filteredReports = reports.filter(r =>
    r.summary.run_name.toLowerCase().includes(searchKeyword.toLowerCase())
  )

  return (
    <div className="reports-page">
      <div className="tabs">
        <button
          className={`tab ${activeTab === 'reports' ? 'active' : ''}`}
          onClick={() => setActiveTab('reports')}
        >
          验收报告 ({reports.length})
        </button>
        <button
          className={`tab ${activeTab === 'runs' ? 'active' : ''}`}
          onClick={() => setActiveTab('runs')}
        >
          测试执行记录 ({testRuns.length})
        </button>
      </div>

      <div className="report-layout">
        <div className="report-list">
          {activeTab === 'reports' && (
            <>
              <div className="report-search">
                <input
                  type="text"
                  placeholder="搜索报告名称..."
                  value={searchKeyword}
                  onChange={e => setSearchKeyword(e.target.value)}
                  className="report-search-input"
                />
                <span className="report-search-count">共 {filteredReports.length} 条</span>
              </div>
              {filteredReports.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon">暂无</div>
                  <p>暂无报告<br />请先在仪表盘执行测试</p>
                </div>
              ) : (
                filteredReports.map((report) => (
                  <div
                    key={report.id}
                    className={`report-item ${selectedReport?.id === report.id ? 'selected' : ''}`}
                    onClick={() => editingReportId !== report.id && viewReport(report)}
                  >
                    <div className="report-item-header">
                      {editingReportId === report.id ? (
                        <input
                          className="report-rename-input"
                          value={editName}
                          onChange={e => setEditName(e.target.value)}
                          onKeyDown={e => {
                            if (e.key === 'Enter') confirmRename(report.id, e as unknown as React.MouseEvent)
                            if (e.key === 'Escape') cancelRename(e as unknown as React.MouseEvent)
                          }}
                          onClick={e => e.stopPropagation()}
                          autoFocus
                          maxLength={200}
                        />
                      ) : (
                        <span className="report-name">{report.summary.run_name}</span>
                      )}
                      <div className="report-item-actions">
                        <span className={`pass-rate-badge ${report.is_100_percent_pass ? 'success' : 'danger'}`}>
                          {report.summary.pass_rate}%
                        </span>
                        {editingReportId === report.id ? (
                          <>
                            <button
                              className="report-action-btn confirm"
                              onClick={(e) => confirmRename(report.id, e)}
                              title="确认修改"
                            >✅</button>
                            <button
                              className="report-action-btn cancel"
                              onClick={cancelRename}
                              title="取消"
                            >❌</button>
                          </>
                        ) : (
                          <>
                            <button
                              className="report-action-btn download"
                              onClick={async (e) => {
                                e.stopPropagation()
                                try {
                                  const res = await api.getReport(report.id)
                                  const full = res.data
                                  const md = reportToMarkdown(full)
                                  const name = full.summary.run_name.replace(/[\\/:*?"<>|]/g, '_')
                                  downloadFile(`${name}.md`, md, 'text/markdown;charset=utf-8')
                                } catch { /* ignore */ }
                              }}
                              title="下载报告 (Markdown)"
                            >⬇</button>
                            <button
                              className="report-action-btn rename"
                              onClick={(e) => startRename(report, e)}
                              title="重命名报告"
                            >✏️</button>
                            <button
                              className="report-delete-btn"
                              onClick={(e) => handleDeleteReport(report.id, e)}
                              title="删除报告"
                            >🗑️</button>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="report-meta">
                      {report.summary.passed}/{report.summary.total_tests} 通过
                      · {report.summary.duration_seconds}s
                      · {new Date(report.summary.generated_at).toLocaleString('zh-CN')}
                    </div>
                    {report.is_100_percent_pass && (
                      <div className="approval-ready-badge">可审批上线</div>
                    )}
                  </div>
                ))
              )}
            </>
          )}
          {activeTab === 'runs' && (
            testRuns.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">暂无</div>
                <p>暂无测试记录</p>
              </div>
            ) : (
              testRuns.map((run) => (
                <div
                  key={run.id}
                  className={`report-item ${selectedRun?.id === run.id ? 'selected' : ''}`}
                  onClick={() => viewRun(run.id)}
                >
                  <div className="report-item-header">
                    <span className="report-name">{run.name}</span>
                    <StatusBadge status={run.status} />
                  </div>
                  <div className="report-meta">
                    {run.passed}/{run.total} 通过 · 通过率 {run.pass_rate}%
                  </div>
                </div>
              ))
            )
          )}
        </div>

        <div className="report-detail">
          {selectedReport && activeTab === 'reports' && (
            <div className="report-detail-content">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                <h2>{selectedReport.summary.run_name} — 验收报告</h2>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => {
                      const md = reportToMarkdown(selectedReport)
                      const name = selectedReport.summary.run_name.replace(/[\\/:*?"<>|]/g, '_')
                      downloadFile(`${name}.md`, md, 'text/markdown;charset=utf-8')
                    }}
                    title="下载为 Markdown"
                  >⬇ 下载 Markdown</button>
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => {
                      const name = selectedReport.summary.run_name.replace(/[\\/:*?"<>|]/g, '_')
                      downloadFile(`${name}.json`, JSON.stringify(selectedReport, null, 2), 'application/json;charset=utf-8')
                    }}
                    title="下载为 JSON"
                  >📋 下载 JSON</button>
                </div>
              </div>

              <div className="summary-cards">
                <div className="mini-card">
                  <div className="mini-value">{selectedReport.summary.total_tests}</div>
                  <div className="mini-label">总用例</div>
                </div>
                <div className="mini-card success">
                  <div className="mini-value">{selectedReport.summary.passed}</div>
                  <div className="mini-label">通过</div>
                </div>
                <div className="mini-card danger">
                  <div className="mini-value">{selectedReport.summary.failed}</div>
                  <div className="mini-label">失败</div>
                </div>
                <div className="mini-card warning">
                  <div className="mini-value">{selectedReport.summary.errors}</div>
                  <div className="mini-label">异常</div>
                </div>
                <div className="mini-card primary">
                  <div className="mini-value">{selectedReport.summary.pass_rate}%</div>
                  <div className="mini-label">通过率</div>
                </div>
                <div className="mini-card">
                  <div className="mini-value">{selectedReport.summary.duration_seconds}s</div>
                  <div className="mini-label">耗时</div>
                </div>
              </div>

              {selectedReport.error_details.length > 0 && (
                <div className="error-section">
                  <h3>异常详情</h3>
                  {selectedReport.error_details.map((err, idx) => (
                    <div key={idx} className="error-card">
                      <div className="error-card-header">
                        <span className="error-type">{err.error_type}</span>
                        <strong>{err.test_case_name}</strong>
                        <code>{err.test_case_id}</code>
                      </div>
                      <p className="error-msg">{err.error_message}</p>
                      {err.stack_trace && (
                        <pre className="error-trace">{err.stack_trace}</pre>
                      )}
                    </div>
                  ))}
                </div>
              )}

              <div className="recommendations">
                <h3>分析建议</h3>
                <ul>
                  {selectedReport.recommendations.map((rec, idx) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ul>
              </div>

              <div className="report-meta-footer">
                报告生成时间: {new Date(selectedReport.summary.generated_at).toLocaleString('zh-CN')}
              </div>
            </div>
          )}

          {selectedRun && activeTab === 'runs' && (
            <div className="report-detail-content">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                <h2>{selectedRun.name} — 测试详情</h2>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => {
                      const md = testRunToMarkdown(selectedRun)
                      const name = selectedRun.name.replace(/[\\/:*?"<>|]/g, '_')
                      downloadFile(`${name}.md`, md, 'text/markdown;charset=utf-8')
                    }}
                    title="下载为 Markdown"
                  >⬇ 下载 Markdown</button>
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => {
                      const name = selectedRun.name.replace(/[\\/:*?"<>|]/g, '_')
                      downloadFile(`${name}.json`, JSON.stringify(selectedRun, null, 2), 'application/json;charset=utf-8')
                    }}
                    title="下载为 JSON"
                  >📋 下载 JSON</button>
                </div>
              </div>

              <div className="summary-cards">
                <div className="mini-card">
                  <div className="mini-value">{selectedRun.total}</div>
                  <div className="mini-label">总用例</div>
                </div>
                <div className="mini-card success">
                  <div className="mini-value">{selectedRun.passed}</div>
                  <div className="mini-label">通过</div>
                </div>
                <div className="mini-card danger">
                  <div className="mini-value">{selectedRun.failed}</div>
                  <div className="mini-label">失败</div>
                </div>
                <div className="mini-card warning">
                  <div className="mini-value">{selectedRun.error}</div>
                  <div className="mini-label">异常</div>
                </div>
              </div>

              <div className="test-results-table">
                <h3>各用例执行结果</h3>
                <table>
                  <thead>
                    <tr>
                      <th>用例ID</th>
                      <th>用例名称</th>
                      <th>状态</th>
                      <th>耗时</th>
                      <th>实际状态码</th>
                      <th>错误信息</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedRun.results.map((r) => (
                      <tr key={r.test_case_id} className={`row-${r.status}`}>
                        <td><code>{r.test_case_id}</code></td>
                        <td>{r.test_case_name}</td>
                        <td><StatusBadge status={r.status} /></td>
                        <td>{r.duration_ms}ms</td>
                        <td>{r.actual_status ?? '-'}</td>
                        <td className="error-cell">{r.error_message || '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {!selectedReport && !selectedRun && (
            <div className="empty-detail">
              <div className="empty-icon">-</div>
              <p>选择一个报告或测试记录查看详情</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
