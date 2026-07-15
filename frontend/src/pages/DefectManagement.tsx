import React, { useState, useEffect } from 'react'
import { api } from '../services/api'
import type { DefectReport, TestExecutionRun } from '../types'

export default function DefectManagementPage() {
  const [defectReports, setDefectReports] = useState<DefectReport[]>([])
  const [runs, setRuns] = useState<TestExecutionRun[]>([])
  const [selectedReport, setSelectedReport] = useState<DefectReport | null>(null)
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedRunId, setSelectedRunId] = useState('')

  useEffect(() => { loadData() }, [])

  async function loadData() {
    try {
      const [dRes, rRes] = await Promise.all([
        api.listDefectReports(), api.listExecutionRuns(),
      ])
      setDefectReports(dRes.data.reports)
      setRuns(rRes.data.runs)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function handleGenerate() {
    if (!selectedRunId) { setMessage('请选择一次测试执行记录'); return }
    setLoading(true); setMessage('')
    try {
      const res = await api.generateDefectReport(selectedRunId)
      setDefectReports(prev => [res.data.report, ...prev])
      setSelectedReport(res.data.report)
      setMessage(`缺陷报告生成成功，共 ${res.data.report.total_defects} 个缺陷`)
    } catch (e: any) { setMessage(`生成失败: ${e.message}`) }
    finally { setLoading(false) }
  }

  async function handleDelete(reportId: string) {
    if (!confirm('确定删除此缺陷报告？')) return
    try {
      await api.deleteDefectReport(reportId)
      if (selectedReport?.id === reportId) setSelectedReport(null)
      setMessage('删除成功')
      loadData()
    } catch (e: any) { setMessage(`删除失败: ${e.message}`) }
  }

  const severityColors: Record<string, string> = {
    critical: '#ef4444', major: '#f97316', minor: '#eab308', trivial: '#6b7280',
  }

  return (
    <div className="page-container">
      <h2>🐛 测试缺陷管理</h2>
      <p className="section-desc">
        根据测试执行结果自动汇总测试缺陷，生成缺陷报告。后续可直接将缺陷反馈给开发 Agent 进行修复。
      </p>
      {message && <div className={`api-message ${message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 生成缺陷报告 */}
      <div className="section">
        <h3>🔍 生成缺陷报告</h3>
        <div className="card">
          <div className="form-row">
            <div className="form-group" style={{ flex: 1 }}>
              <label>选择测试执行记录</label>
              <select value={selectedRunId} onChange={(e) => setSelectedRunId(e.target.value)}>
                <option value="">-- 请选择 --</option>
                {runs.map(r => (
                  <option key={r.id} value={r.id}>
                    {r.id.slice(0, 8)}... | {r.total}条 | 通过率{r.pass_rate}% | {r.started_at ? new Date(r.started_at).toLocaleString() : ''}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <button className="btn btn-primary btn-lg" onClick={handleGenerate} disabled={loading || !selectedRunId}
            style={{ marginTop: 12, width: '100%' }}>
            {loading ? '🔄 正在生成缺陷报告...' : '🔍 生成缺陷报告'}
          </button>
        </div>
      </div>

      {/* 缺陷报告列表 */}
      <div className="section">
        <h3>📋 缺陷报告列表 ({defectReports.length})</h3>
        {defectReports.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>暂无缺陷报告，请先执行测试并生成</div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: selectedReport ? '1fr 1fr' : '1fr', gap: 16 }}>
            <table className="data-table">
              <thead><tr>
                <th>标题</th><th>缺陷总数</th><th>致命</th><th>严重</th><th>一般/轻微</th><th>生成时间</th><th>操作</th>
              </tr></thead>
              <tbody>
                {defectReports.map(r => (
                  <tr key={r.id} style={{ background: selectedReport?.id === r.id ? '#fef2f2' : undefined }}>
                    <td><a href="#" onClick={(e) => { e.preventDefault(); setSelectedReport(r) }}>{r.title}</a></td>
                    <td style={{ fontWeight: 600 }}>{r.total_defects}</td>
                    <td style={{ color: '#ef4444', fontWeight: 600 }}>{r.critical_count}</td>
                    <td style={{ color: '#f97316', fontWeight: 600 }}>{r.major_count}</td>
                    <td>{r.minor_count}/{r.trivial_count}</td>
                    <td>{new Date(r.generated_at).toLocaleString()}</td>
                    <td>
                      <a href={api.downloadDefectReportUrl(r.id)} download className="btn btn-sm" style={{ marginRight: 4 }}>下载</a>
                      <button className="btn btn-sm btn-danger" onClick={() => handleDelete(r.id)}>删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 缺陷详情 */}
            {selectedReport && (
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
                  <h4 style={{ margin: 0 }}>{selectedReport.title}</h4>
                  <button className="btn btn-sm" onClick={() => setSelectedReport(null)}>关闭</button>
                </div>

                {/* 统计 */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 8, marginBottom: 16 }}>
                  {(['critical', 'major', 'minor', 'trivial'] as const).map(sev => {
                    const count = selectedReport[`${sev}_count` as keyof DefectReport] as number
                    return (
                      <div key={sev} style={{ textAlign: 'center', padding: 8, borderRadius: 6, background: severityColors[sev] + '20', border: `1px solid ${severityColors[sev]}40` }}>
                        <div style={{ fontSize: 20, fontWeight: 700, color: severityColors[sev] }}>{count}</div>
                        <div style={{ fontSize: 12 }}>{{ critical: '致命', major: '严重', minor: '一般', trivial: '轻微' }[sev]}</div>
                      </div>
                    )
                  })}
                </div>

                {/* 缺陷列表 */}
                {selectedReport.defects.length === 0 ? (
                  <div style={{ textAlign: 'center', color: '#10b981', padding: 20 }}>✅ 无缺陷！所有用例通过。</div>
                ) : (
                  <div style={{ maxHeight: 400, overflowY: 'auto' }}>
                    <table className="data-table" style={{ fontSize: 13 }}>
                      <thead><tr>
                        <th>编号</th><th>标题</th><th>阶段</th><th>严重程度</th><th>描述</th>
                      </tr></thead>
                      <tbody>
                        {selectedReport.defects.map(d => (
                          <tr key={d.id}>
                            <td>{d.case_number}</td>
                            <td>{d.case_title}</td>
                            <td>{{ unit: '单元', integration: '集成', system: '系统', acceptance: '验收' }[d.test_phase] || d.test_phase}</td>
                            <td><span style={{ color: severityColors[d.severity], fontWeight: 600 }}>{{ critical: '致命', major: '严重', minor: '一般', trivial: '轻微' }[d.severity]}</span></td>
                            <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={d.description}>{d.description}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* LLM报告内容 */}
                {selectedReport.content && (
                  <details style={{ marginTop: 16 }}>
                    <summary style={{ cursor: 'pointer', fontWeight: 600 }}>📄 AI 缺陷分析报告</summary>
                    <div className="doc-preview" style={{ marginTop: 8, whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: 13, background: '#f8f9fa', padding: 12, borderRadius: 6, maxHeight: 300, overflowY: 'auto' }}>
                      {selectedReport.content}
                    </div>
                  </details>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
