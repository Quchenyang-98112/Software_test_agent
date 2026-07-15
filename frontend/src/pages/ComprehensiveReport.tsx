import React, { useState, useEffect } from 'react'
import { api } from '../services/api'
import type { ComprehensiveReport } from '../types'

export default function ComprehensiveReportPage() {
  const [reports, setReports] = useState<ComprehensiveReport[]>([])
  const [selectedReport, setSelectedReport] = useState<ComprehensiveReport | null>(null)
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)

  // 统计数据
  const [reqCount, setReqCount] = useState(0)
  const [srcCount, setSrcCount] = useState(0)
  const [planCount, setPlanCount] = useState(0)
  const [designCount, setDesignCount] = useState(0)
  const [runCount, setRunCount] = useState(0)
  const [defectCount, setDefectCount] = useState(0)

  useEffect(() => { loadData() }, [])

  async function loadData() {
    try {
      const [repRes, reqRes, srcRes, planRes, desRes, runRes, defRes] = await Promise.all([
        api.listComprehensiveReports(),
        api.listRequirements().catch(() => ({ data: { documents: [] } })),
        api.listSources().catch(() => ({ data: { sources: [] } })),
        api.listTestPlans().catch(() => ({ data: { plans: [] } })),
        api.listTestCaseDesigns().catch(() => ({ data: { designs: [] } })),
        api.listExecutionRuns().catch(() => ({ data: { runs: [] } })),
        api.listDefectReports().catch(() => ({ data: { reports: [] } })),
      ])
      setReports(repRes.data.reports)
      setReqCount(reqRes.data.documents.length)
      setSrcCount(srcRes.data.sources.length)
      setPlanCount(planRes.data.plans.length)
      setDesignCount(desRes.data.designs.length)
      setRunCount(runRes.data.runs.length)
      setDefectCount(defRes.data.reports.length)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function handleGenerate() {
    setLoading(true); setMessage('')
    try {
      const res = await api.generateComprehensiveReport()
      setReports(prev => [res.data.report, ...prev])
      setSelectedReport(res.data.report)
      setMessage('综合测试报告生成成功')
    } catch (e: any) { setMessage(`生成失败: ${e.message}`) }
    finally { setLoading(false) }
  }

  async function handleDelete(reportId: string) {
    if (!confirm('确定删除此报告？')) return
    try {
      await api.deleteComprehensiveReport(reportId)
      if (selectedReport?.id === reportId) setSelectedReport(null)
      setMessage('删除成功')
      loadData()
    } catch (e: any) { setMessage(`删除失败: ${e.message}`) }
  }

  return (
    <div className="page-container">
      <h2>📄 综合测试报告</h2>
      <p className="section-desc">
        汇总需求文档、源码、测试计划、用例设计、执行日志、执行结果、缺陷报告等全部产出物，
        由 LLM 生成完整的综合测试报告，支持下载。
      </p>
      {message && <div className={`api-message ${message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 数据概览 */}
      <div className="section">
        <h3>📊 当前测试数据概览</h3>
        <div className="data-cards">
          <div className="data-card">
            <div className="data-card-icon">📋</div>
            <div className="data-card-num">{reqCount}</div>
            <div className="data-card-label">需求文档</div>
          </div>
          <div className="data-card">
            <div className="data-card-icon">💻</div>
            <div className="data-card-num">{srcCount}</div>
            <div className="data-card-label">源码文件</div>
          </div>
          <div className="data-card">
            <div className="data-card-icon">📝</div>
            <div className="data-card-num">{planCount}</div>
            <div className="data-card-label">测试计划</div>
          </div>
          <div className="data-card">
            <div className="data-card-icon">📊</div>
            <div className="data-card-num">{designCount}</div>
            <div className="data-card-label">用例设计</div>
          </div>
          <div className="data-card">
            <div className="data-card-icon">🚀</div>
            <div className="data-card-num">{runCount}</div>
            <div className="data-card-label">执行记录</div>
          </div>
          <div className="data-card">
            <div className="data-card-icon">🐛</div>
            <div className="data-card-num">{defectCount}</div>
            <div className="data-card-label">缺陷报告</div>
          </div>
        </div>
      </div>

      {/* 生成报告 */}
      <div className="section">
        <h3>🔄 生成综合测试报告</h3>
        <div className="card">
          <p style={{ color: '#666', marginBottom: 12 }}>
            将自动汇总以下所有文档生成综合报告：
            {reqCount > 0 && <> 📋 {reqCount}份需求文档</>}
            {srcCount > 0 && <> 💻 {srcCount}个源码文件</>}
            {planCount > 0 && <> 📝 {planCount}份测试计划</>}
            {designCount > 0 && <> 📊 {designCount}份用例设计</>}
            {runCount > 0 && <> 🚀 {runCount}条执行记录</>}
            {defectCount > 0 && <> 🐛 {defectCount}份缺陷报告</>}
          </p>
          <button className="btn btn-primary btn-lg" onClick={handleGenerate} disabled={loading}
            style={{ width: '100%' }}>
            {loading ? '🔄 LLM 正在生成综合报告...' : '🚀 生成综合测试报告'}
          </button>
        </div>
      </div>

      {/* 报告列表 */}
      <div className="section">
        <h3>📋 综合报告列表 ({reports.length})</h3>
        {reports.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>暂无报告，请先生成</div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: selectedReport ? '1fr 1fr' : '1fr', gap: 16 }}>
            <table className="data-table">
              <thead><tr>
                <th>标题</th><th>版本</th><th>生成时间</th><th>状态</th><th>操作</th>
              </tr></thead>
              <tbody>
                {reports.map(r => (
                  <tr key={r.id} style={{ background: selectedReport?.id === r.id ? '#eef2ff' : undefined }}>
                    <td><a href="#" onClick={(e) => { e.preventDefault(); setSelectedReport(r) }}>{r.title}</a></td>
                    <td>{r.version}</td>
                    <td>{new Date(r.generated_at).toLocaleString()}</td>
                    <td><span className="badge">{r.status}</span></td>
                    <td>
                      <a href={api.downloadComprehensiveReportUrl(r.id)} download className="btn btn-sm" style={{ marginRight: 4 }}>下载</a>
                      <button className="btn btn-sm btn-danger" onClick={() => handleDelete(r.id)}>删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 报告预览 */}
            {selectedReport && (
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
                  <h4 style={{ margin: 0 }}>{selectedReport.title}</h4>
                  <div>
                    <a href={api.downloadComprehensiveReportUrl(selectedReport.id)} download className="btn btn-sm">下载</a>
                    <button className="btn btn-sm" onClick={() => setSelectedReport(null)} style={{ marginLeft: 8 }}>关闭</button>
                  </div>
                </div>
                {selectedReport.summary && (
                  <div style={{ background: '#eef2ff', padding: 12, borderRadius: 6, marginBottom: 12, fontSize: 14 }}>
                    <strong>摘要：</strong>{selectedReport.summary}
                  </div>
                )}
                <div className="doc-preview" style={{ maxHeight: 500, overflowY: 'auto', whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: 13, background: '#f8f9fa', padding: 12, borderRadius: 6 }}>
                  {selectedReport.content}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
