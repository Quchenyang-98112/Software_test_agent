import { useState, useEffect, useMemo } from 'react'
import { api } from '../services/api'
import StatusBadge from '../components/StatusBadge'
import type { Report, ApprovalResponse } from '../types'

/** 通用文件下载 */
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

/** 生成审批记录 Markdown */
function approvalToMarkdown(report: Report, approval: ApprovalResponse | null, isApproved: boolean): string {
  const s = report.summary
  const lines = [
    `# 审批记录 — ${s.run_name}`,
    '',
    '## 测试结果',
    '',
    `| 指标 | 数值 |`,
    `|------|------|`,
    `| 总用例 | ${s.total_tests} |`,
    `| 通过 | ${s.passed} |`,
    `| 失败 | ${s.failed} |`,
    `| 异常 | ${s.errors} |`,
    `| 通过率 | ${s.pass_rate}% |`,
    `| 耗时 | ${s.duration_seconds}s |`,
    `| 测试时间 | ${new Date(s.generated_at).toLocaleString('zh-CN')} |`,
    '',
  ]
  if (isApproved && approval) {
    lines.push('## 审批状态: ✅ 已审批', '')
    lines.push(`- **审批人**: ${approval.approver}`)
    lines.push(`- **审批意见**: ${approval.comments}`)
    if (approval.approved_at) lines.push(`- **审批时间**: ${new Date(approval.approved_at).toLocaleString('zh-CN')}`)
    lines.push(`- **流水线阶段**: ${approval.pipeline_stage}`)
  } else if (report.is_100_percent_pass) {
    lines.push('## 审批状态: ⏳ 待审批', '')
    lines.push('测试已100%通过，等待人工审批上线。')
  } else {
    lines.push('## 审批状态: 🚫 未通过', '')
    lines.push(`测试通过率 ${s.pass_rate}%，未达到100%，无法审批上线。`)
  }
  lines.push('')
  lines.push('---')
  lines.push(`*报告ID: ${report.id} | 审批ID: ${approval?.id || 'N/A'}*`)
  return lines.join('\n')
}

type FilterTab = 'all' | 'pending' | 'approved'

export default function ApprovalPage() {
  const [reports, setReports] = useState<Report[]>([])
  const [selectedReport, setSelectedReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(false)
  const [approving, setApproving] = useState(false)
  const [result, setResult] = useState<{ message: string; approval?: ApprovalResponse; devDocId?: string; userDocId?: string } | null>(null)
  const [approvals, setApprovals] = useState<ApprovalResponse[]>([])
  const [activeTab, setActiveTab] = useState<FilterTab>('all')
  const [searchKeyword, setSearchKeyword] = useState('')
  const [dateFilter, setDateFilter] = useState('') // yyyy-MM-dd

  const fetchData = async () => {
    try {
      const [reportsRes, approvalsRes] = await Promise.all([
        api.listReports(),
        api.listApprovals(),
      ])
      setReports(reportsRes.data?.reports || [])
      setApprovals(approvalsRes.data?.approvals || [])
    } catch (e) {
      console.error(e)
    }
  }

  useEffect(() => {
    fetchData()
  }, [])

  // 判断报告是否已审批
  const isReportApproved = (report: Report) => {
    return approvals.some(a => a.report_id === report.id && a.status === 'approved')
  }

  // 筛选后的报告列表
  const filteredReports = useMemo(() => {
    let list = [...reports]

    // 按状态筛选
    if (activeTab === 'pending') {
      list = list.filter(r => !isReportApproved(r))
    } else if (activeTab === 'approved') {
      list = list.filter(r => isReportApproved(r))
    }

    // 按关键词搜索
    if (searchKeyword.trim()) {
      const kw = searchKeyword.trim().toLowerCase()
      list = list.filter(r =>
        r.summary.run_name.toLowerCase().includes(kw) ||
        r.id.toLowerCase().includes(kw)
      )
    }

    // 按日期筛选
    if (dateFilter) {
      const filterDate = new Date(dateFilter)
      const filterDateStr = filterDate.toISOString().split('T')[0]
      list = list.filter(r => {
        const reportDate = new Date(r.summary.generated_at).toISOString().split('T')[0]
        return reportDate === filterDateStr
      })
    }

    // 按时间倒序
    list.sort((a, b) => new Date(b.summary.generated_at).getTime() - new Date(a.summary.generated_at).getTime())

    return list
  }, [reports, approvals, activeTab, searchKeyword, dateFilter])

  const pendingCount = reports.filter(r => !isReportApproved(r)).length
  const approvedCount = reports.filter(r => isReportApproved(r)).length

  const viewReport = async (report: Report) => {
    setLoading(true)
    try {
      const res = await api.getReport(report.id)
      setSelectedReport(res.data)
      setResult(null)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const handleApprove = async () => {
    if (!selectedReport) return
    setApproving(true)
    try {
      const res = await api.approveRelease(selectedReport.summary.run_id)
      setResult({
        message: res.message,
        approval: res.data.approval,
        devDocId: res.data.documents.dev_manual_id,
        userDocId: res.data.documents.user_guide_id,
      })
      await fetchData()
    } catch (e: unknown) {
      setResult({ message: `${e instanceof Error ? e.message : '审批失败'}` })
    } finally {
      setApproving(false)
    }
  }

  const canApprove = selectedReport?.is_100_percent_pass && !isReportApproved(selectedReport)

  return (
    <div className="approval-page">
      <div className="approval-banner">
        <div className="banner-content">
          <h2>人工审批 · 上线确认</h2>
          <p>
            第二道质量卡点 —— 确认测试100%通过后，点击"同意上线"自动合入主干并部署
          </p>
        </div>
      </div>

      {/* 筛选栏 */}
      <div className="approval-filter-bar">
        <div className="filter-tabs">
          <button
            className={`filter-tab ${activeTab === 'all' ? 'active' : ''}`}
            onClick={() => setActiveTab('all')}
          >
            全部报告
            <span className="filter-badge">{reports.length}</span>
          </button>
          <button
            className={`filter-tab ${activeTab === 'pending' ? 'active' : ''}`}
            onClick={() => setActiveTab('pending')}
          >
            待审批
            <span className="filter-badge pending">{pendingCount}</span>
          </button>
          <button
            className={`filter-tab ${activeTab === 'approved' ? 'active' : ''}`}
            onClick={() => setActiveTab('approved')}
          >
            已审批
            <span className="filter-badge approved">{approvedCount}</span>
          </button>
        </div>
        <div className="filter-controls">
          <input
            type="text"
            className="filter-search-input"
            placeholder="搜索报告名称或ID..."
            value={searchKeyword}
            onChange={e => setSearchKeyword(e.target.value)}
          />
          <input
            type="date"
            className="filter-date-input"
            value={dateFilter}
            onChange={e => setDateFilter(e.target.value)}
            title="按日期筛选"
          />
          {(searchKeyword || dateFilter) && (
            <button
              className="btn btn-outline btn-sm"
              onClick={() => { setSearchKeyword(''); setDateFilter('') }}
            >
              清除筛选
            </button>
          )}
        </div>
      </div>

      <div className="approval-layout">
        <div className="approval-report-list">
          <h3>
            {activeTab === 'all' ? '全部报告' : activeTab === 'pending' ? '待审批报告' : '已审批报告'}
            <span className="report-count">({filteredReports.length})</span>
          </h3>
          {filteredReports.length === 0 ? (
            <div className="empty-state">
              <p>
                {activeTab === 'pending'
                  ? '暂无待审批报告'
                  : activeTab === 'approved'
                    ? '暂无已审批报告'
                    : '暂无报告，请先在仪表盘执行测试'}
              </p>
            </div>
          ) : (
            filteredReports.map((report) => {
              const approved = isReportApproved(report)
              return (
                <div
                  key={report.id}
                  className={`report-item ${selectedReport?.id === report.id ? 'selected' : ''} ${report.is_100_percent_pass ? 'approvable' : ''} ${approved ? 'approved-item' : ''}`}
                  onClick={() => viewReport(report)}
                >
                  <div className="report-item-header">
                    <span className="report-name">{report.summary.run_name}</span>
                    <span className={`pass-rate-badge ${report.is_100_percent_pass ? 'success' : 'danger'}`}>
                      {report.summary.pass_rate}%
                    </span>
                  </div>
                  <div className="report-meta">
                    {report.summary.passed}/{report.summary.total_tests} 通过
                    <span className="report-date">
                      {new Date(report.summary.generated_at).toLocaleString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>
                  {approved ? (
                    <div className="approval-status-badge approved">✓ 已审批</div>
                  ) : report.is_100_percent_pass ? (
                    <div className="approval-ready-badge">可审批</div>
                  ) : (
                    <div className="approval-blocked-badge">未通过</div>
                  )}
                </div>
              )
            })
          )}
        </div>

        <div className="approval-panel">
          {selectedReport ? (
            <div className="approval-detail">
              <div className="approval-detail-header">
                <h3>{selectedReport.summary.run_name}</h3>
                <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                  {isReportApproved(selectedReport) && (
                    <span className="detail-approved-tag">✓ 已审批</span>
                  )}
                  <button
                    className="btn btn-outline btn-sm"
                    onClick={() => {
                      const currentApproval = approvals.find(a => a.report_id === selectedReport.id) || null
                      const md = approvalToMarkdown(selectedReport, currentApproval, isReportApproved(selectedReport))
                      const name = selectedReport.summary.run_name.replace(/[\\/:*?"<>|]/g, '_')
                      downloadFile(`审批记录_${name}.md`, md, 'text/markdown;charset=utf-8')
                    }}
                    title="下载审批记录 (Markdown)"
                  >⬇ 下载审批记录</button>
                </div>
              </div>

              <div className="big-pass-rate">
                <div className={`big-rate ${selectedReport.is_100_percent_pass ? 'success' : 'danger'}`}>
                  {selectedReport.summary.pass_rate}%
                </div>
                <div className="big-rate-label">通过率</div>
              </div>

              <div className="approval-stats">
                <div className="a-stat">
                  <span className="a-stat-val">{selectedReport.summary.total_tests}</span>
                  <span className="a-stat-label">总用例</span>
                </div>
                <div className="a-stat success">
                  <span className="a-stat-val">{selectedReport.summary.passed}</span>
                  <span className="a-stat-label">通过</span>
                </div>
                <div className="a-stat danger">
                  <span className="a-stat-val">{selectedReport.summary.failed}</span>
                  <span className="a-stat-label">失败</span>
                </div>
                <div className="a-stat warning">
                  <span className="a-stat-val">{selectedReport.summary.errors}</span>
                  <span className="a-stat-label">异常</span>
                </div>
              </div>

              {isReportApproved(selectedReport) ? (
                <div className="approval-ready" style={{ background: '#f0fdf4', border: '1px solid #86efac' }}>
                  <div className="ready-icon" style={{ color: '#22c55e' }}>✓</div>
                  <p>该报告已通过审批</p>
                  <p className="ready-sub">已自动合入主干并部署</p>
                  {(() => {
                    const a = approvals.find(ap => ap.report_id === selectedReport.id)
                    return a ? (
                      <p className="approval-hint">
                        审批人: {a.approver} · {a.approved_at ? new Date(a.approved_at).toLocaleString('zh-CN') : '-'}
                      </p>
                    ) : null
                  })()}
                </div>
              ) : canApprove ? (
                <div className="approval-ready">
                  <div className="ready-icon">OK</div>
                  <p>所有测试用例100%通过！</p>
                  <p className="ready-sub">代码质量达标，可以提交审批上线</p>
                  <button
                    className="btn btn-success btn-xl"
                    onClick={handleApprove}
                    disabled={approving}
                  >
                    {approving ? '审批中...' : '同意上线'}
                  </button>
                  <p className="approval-hint">点击后将自动合入主干并部署</p>
                </div>
              ) : (
                <div className="approval-blocked">
                  <div className="blocked-icon">BLOCK</div>
                  <p>测试未100%通过，无法审批上线</p>
                  <p className="blocked-sub">
                    当前通过率 {selectedReport.summary.pass_rate}%, 请修复失败用例后重新测试
                  </p>
                </div>
              )}

              {result && (
                <div className={`approval-result ${result.approval ? 'success' : 'error'}`}>
                  <p>{result.message}</p>
                  {result.devDocId && (
                    <p className="doc-links">
                      文档已生成:
                      <a href="/docs"> 查看文档中心</a>
                    </p>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="empty-detail">
              <div className="empty-icon">-</div>
              <p>选择一个测试报告进行审批</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
