import React, { useState, useEffect, useRef, useMemo } from 'react'
import { api } from '../services/api'
import type { StructuredTestCase, TestExecutionRun, TestExecutionLog, TestExecutionResult, TestPhase } from '../types'

const PHASE_LABELS: Record<string, string> = { unit: '单元测试', integration: '集成测试', system: '系统测试', acceptance: '验收测试' }
const PHASE_ORDER: TestPhase[] = ['unit', 'integration', 'system', 'acceptance']

export default function TestExecutionPage() {
  const [message, setMessage] = useState('')
  const [executing, setExecuting] = useState(false)
  const [currentPhase, setCurrentPhase] = useState('')

  // 用例数据
  const [designs, setDesigns] = useState<{ id: string; case_count: number; updated_at: string }[]>([])
  const [currentDesignId, setCurrentDesignId] = useState('')
  const [allCases, setAllCases] = useState<StructuredTestCase[]>([])
  const [selectedCaseIds, setSelectedCaseIds] = useState<Set<string>>(new Set())

  // 执行状态
  const [logs, setLogs] = useState<TestExecutionLog[]>([])
  const [results, setResults] = useState<TestExecutionResult[]>([])
  const [currentRunId, setCurrentRunId] = useState('')
  const logsRef = useRef<HTMLDivElement>(null)

  // 历史记录
  const [runs, setRuns] = useState<TestExecutionRun[]>([])
  const [selectedRun, setSelectedRun] = useState<TestExecutionRun | null>(null)

  // 日志搜索
  const [logSearch, setLogSearch] = useState('')
  const [logFilterLevel, setLogFilterLevel] = useState('')

  // 结果搜索
  const [resultSearch, setResultSearch] = useState('')
  const [resultFilterStatus, setResultFilterStatus] = useState('')

  useEffect(() => { loadInitialData() }, [])

  async function loadInitialData() {
    try {
      const [dRes, rRes] = await Promise.all([api.listTestCaseDesigns(), api.listExecutionRuns()])
      setDesigns(dRes.data.designs)
      setRuns(rRes.data.runs)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function loadDesignCases(designId: string) {
    setCurrentDesignId(designId)
    try {
      const res = await api.getTestCaseDesign(designId)
      setAllCases(res.data.cases)
      // 默认全选
      setSelectedCaseIds(new Set(res.data.cases.map((c: StructuredTestCase) => c.id)))
    } catch (e: any) { setMessage(`加载用例失败: ${e.message}`) }
  }

  async function loadRunDetail(runId: string) {
    try {
      const res = await api.getExecutionRun(runId)
      setSelectedRun(res.data.run)
      setLogs(res.data.run.logs || [])
      setResults(res.data.run.results || [])
    } catch (e: any) { setMessage(`加载详情失败: ${e.message}`) }
  }

  function toggleCase(id: string) {
    setSelectedCaseIds(prev => {
      const next = new Set(prev)
      if (next.has(id)) { next.delete(id) } else { next.add(id) }
      return next
    })
  }

  function toggleAll() {
    if (selectedCaseIds.size === allCases.length) {
      setSelectedCaseIds(new Set())
    } else {
      setSelectedCaseIds(new Set(allCases.map(c => c.id)))
    }
  }

  function startExecution() {
    if (!currentDesignId) { setMessage('请先选择用例设计'); return }
    if (selectedCaseIds.size === 0) { setMessage('请至少选择一条用例'); return }

    setExecuting(true); setMessage(''); setLogs([]); setResults([]); setCurrentPhase('');
    setSelectedRun(null)

    const caseIds = Array.from(selectedCaseIds)
    api.runPhasedTestsStream(
      { case_ids: caseIds, phases: PHASE_ORDER, target_url: 'http://localhost:8000' },
      (log) => {
        setLogs(prev => [...prev, log])
        logsRef.current?.scrollTo(0, logsRef.current.scrollHeight)
      },
      (result) => {
        setResults(prev => [...prev, result])
      },
      (data) => {
        setCurrentPhase(data.stage)
        setMessage(data.message)
      },
      (run) => {
        setCurrentRunId(run.id)
        setMessage(`测试执行完成！通过率 ${run.pass_rate}%`)
        setExecuting(false)
        loadInitialData()
      },
      (err) => { setMessage(`执行错误: ${err}`); setExecuting(false) },
      () => { setExecuting(false) },
    )
  }

  // 筛选
  const filteredLogs = useMemo(() => logs.filter(l => {
    if (logFilterLevel && l.level !== logFilterLevel) return false
    if (logSearch) return l.message.toLowerCase().includes(logSearch.toLowerCase())
    return true
  }), [logs, logSearch, logFilterLevel])

  const filteredResults = useMemo(() => results.filter(r => {
    if (resultFilterStatus && r.status !== resultFilterStatus) return false
    if (resultSearch) {
      return (r.case_number + r.case_title).toLowerCase().includes(resultSearch.toLowerCase())
    }
    return true
  }), [results, resultSearch, resultFilterStatus])

  // 汇总统计
  const stats = useMemo(() => {
    const data = selectedRun ? selectedRun.results : results
    return {
      total: data.length, passed: data.filter(r => r.status === 'passed').length,
      failed: data.filter(r => r.status === 'failed').length,
      error: data.filter(r => r.status === 'error').length,
      passRate: data.length > 0 ? Math.round(data.filter(r => r.status === 'passed').length / data.length * 10000) / 100 : 0,
    }
  }, [results, selectedRun])

  return (
    <div className="page-container">
      <h2>🚀 测试用例执行</h2>
      <p className="section-desc">按阶段依次执行（单元→集成→系统→验收），实时展示执行日志，执行完成后可查看结果和下载。</p>
      {message && <div className={`api-message ${message.includes('完成') || message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 执行控制 */}
      <div className="section">
        <h3>⚙️ 执行配置</h3>
        <div className="card">
          <div className="form-row">
            <div className="form-group" style={{ flex: 1 }}>
              <label>选择用例设计</label>
              <select value={currentDesignId} onChange={(e) => loadDesignCases(e.target.value)} disabled={executing}>
                <option value="">-- 请选择 --</option>
                {designs.map(d => <option key={d.id} value={d.id}>{d.id.slice(0, 8)}... ({d.case_count}条)</option>)}
              </select>
            </div>
            <div className="form-group" style={{ flex: 2 }}>
              <label>执行阶段顺序</label>
              <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                {PHASE_ORDER.map((p, i) => (
                  <span key={p} style={{
                    padding: '4px 12px', borderRadius: 4, fontSize: 13, fontWeight: 500,
                    background: currentPhase === p ? '#7c3aed' : currentPhase && PHASE_ORDER.indexOf(currentPhase as TestPhase) > i ? '#10b981' : '#e5e7eb',
                    color: currentPhase === p || (currentPhase && PHASE_ORDER.indexOf(currentPhase as TestPhase) > i) ? '#fff' : '#333',
                  }}>{PHASE_LABELS[p]}</span>
                ))}
              </div>
            </div>
          </div>

          {/* 用例选择 */}
          {allCases.length > 0 && (
            <div style={{ marginTop: 16 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <span>选择要执行的用例 ({selectedCaseIds.size}/{allCases.length})</span>
                <button className="btn btn-sm" onClick={toggleAll}>{selectedCaseIds.size === allCases.length ? '取消全选' : '全选'}</button>
              </div>
              <div className="case-check-list" style={{ maxHeight: 200, overflowY: 'auto' }}>
                {PHASE_ORDER.map(phase => {
                  const phaseCases = allCases.filter(c => c.test_phase === phase)
                  if (phaseCases.length === 0) return null
                  return (
                    <div key={phase} style={{ marginBottom: 8 }}>
                      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 4 }}>{PHASE_LABELS[phase]} ({phaseCases.length})</div>
                      {phaseCases.slice(0, 100).map(c => (
                        <label key={c.id} style={{ display: 'flex', alignItems: 'center', padding: '2px 0', cursor: 'pointer', fontSize: 13 }}>
                          <input type="checkbox" checked={selectedCaseIds.has(c.id)} onChange={() => toggleCase(c.id)} disabled={executing} />
                          <span style={{ marginLeft: 6 }}>{c.case_number} - {c.case_title}</span>
                        </label>
                      ))}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          <button className="btn btn-primary btn-lg" onClick={startExecution} disabled={executing || !currentDesignId}
            style={{ marginTop: 16, width: '100%' }}>
            {executing ? `🔄 执行中... [${currentPhase || '准备'}]` : '▶️ 开始分阶段执行测试'}
          </button>
        </div>
      </div>

      {/* 执行日志 和 结果 */}
      {(logs.length > 0 || results.length > 0 || selectedRun) && (
        <div className="section">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <h3 style={{ margin: 0 }}>📋 执行日志 & 结果</h3>
            <div style={{ display: 'flex', gap: 8, fontSize: 14 }}>
              <span>✅ {stats.passed}</span>
              <span>❌ {stats.failed}</span>
              <span>⚠️ {stats.error}</span>
              <span style={{ fontWeight: 600 }}>通过率: {stats.passRate}%</span>
              {(currentRunId || selectedRun?.id) && (
                <>
                  <a href={api.downloadExecutionLogUrl(currentRunId || selectedRun?.id || '')} download className="btn btn-sm">下载日志</a>
                  <a href={api.downloadExecutionResultUrl(currentRunId || selectedRun?.id || '')} download className="btn btn-sm">下载结果</a>
                </>
              )}
            </div>
          </div>

          {/* 日志 */}
          <div className="card" style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
              <input type="text" placeholder="搜索日志..." value={logSearch} onChange={(e) => setLogSearch(e.target.value)} style={{ flex: 1 }} />
              <select value={logFilterLevel} onChange={(e) => setLogFilterLevel(e.target.value)} style={{ width: 100 }}>
                <option value="">全部级别</option>
                <option value="info">info</option><option value="success">success</option>
                <option value="warning">warning</option><option value="error">error</option>
              </select>
              <span style={{ fontSize: 13, color: '#666', alignSelf: 'center' }}>{filteredLogs.length}/{logs.length}</span>
            </div>
            <div ref={logsRef} className="log-console" style={{ maxHeight: 400, overflowY: 'auto', background: '#1e1e2e', color: '#cdd6f4', padding: 12, borderRadius: 6, fontFamily: 'monospace', fontSize: 13 }}>
              {filteredLogs.length === 0 ? <div style={{ color: '#666' }}>暂无日志</div> :
                filteredLogs.map((l, i) => (
                  <div key={i} style={{
                    color: l.level === 'error' ? '#f38ba8' : l.level === 'success' ? '#a6e3a1' : l.level === 'warning' ? '#fab387' : '#cdd6f4',
                    padding: '1px 0',
                  }}>
                    [{new Date(l.timestamp).toLocaleTimeString()}] [{l.level.toUpperCase()}] [{l.phase}] {l.message}
                  </div>
                ))
              }
              {executing && <div className="test-log-pulse" style={{ marginTop: 8 }}>执行中...</div>}
            </div>
          </div>

          {/* 结果表格 */}
          <div className="card">
            <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
              <input type="text" placeholder="搜索结果..." value={resultSearch} onChange={(e) => setResultSearch(e.target.value)} style={{ flex: 1 }} />
              <select value={resultFilterStatus} onChange={(e) => setResultFilterStatus(e.target.value)} style={{ width: 100 }}>
                <option value="">全部状态</option>
                <option value="passed">通过</option><option value="failed">失败</option><option value="error">错误</option>
              </select>
            </div>
            <table className="data-table" style={{ fontSize: 13 }}>
              <thead><tr>
                <th>用例编号</th><th>标题</th><th>阶段</th><th>状态</th><th>耗时(ms)</th><th>实际状态码</th><th>错误信息</th>
              </tr></thead>
              <tbody>
                {filteredResults.length === 0 ? <tr><td colSpan={7} style={{ textAlign: 'center', color: '#999' }}>暂无结果</td></tr> :
                  filteredResults.map(r => (
                    <tr key={r.case_id}>
                      <td>{r.case_number}</td>
                      <td>{r.case_title}</td>
                      <td>{PHASE_LABELS[r.test_phase] || r.test_phase}</td>
                      <td>
                        <span className={`badge ${r.status === 'passed' ? 'badge-success' : r.status === 'failed' ? 'badge-error' : 'badge-warning'}`}>
                          {r.status === 'passed' ? '通过' : r.status === 'failed' ? '失败' : '错误'}
                        </span>
                      </td>
                      <td>{r.duration_ms}</td>
                      <td>{r.actual_status || '-'}</td>
                      <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={r.error_message}>{r.error_message || '-'}</td>
                    </tr>
                  ))
                }
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 历史执行记录 */}
      <div className="section">
        <h3>📜 执行历史 ({runs.length})</h3>
        {runs.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>暂无执行记录</div>
        ) : (
          <table className="data-table">
            <thead><tr>
              <th>运行ID</th><th>状态</th><th>时间</th><th>总数</th><th>通过</th><th>失败</th><th>通过率</th><th>操作</th>
            </tr></thead>
            <tbody>
              {runs.map(r => (
                <tr key={r.id}>
                  <td style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.id.slice(0, 12)}...</td>
                  <td><span className={`badge ${r.pass_rate >= 90 ? 'badge-success' : 'badge-error'}`}>{r.status}</span></td>
                  <td>{r.started_at ? new Date(r.started_at).toLocaleString() : '-'}</td>
                  <td>{r.total}</td><td>{r.passed}</td><td>{r.failed}</td>
                  <td style={{ fontWeight: 600, color: r.pass_rate >= 90 ? '#10b981' : '#ef4444' }}>{r.pass_rate}%</td>
                  <td>
                    <button className="btn btn-sm" onClick={() => loadRunDetail(r.id)} style={{ marginRight: 4 }}>详情</button>
                    <a href={api.downloadExecutionLogUrl(r.id)} download className="btn btn-sm" style={{ marginRight: 4 }}>日志</a>
                    <a href={api.downloadExecutionResultUrl(r.id)} download className="btn btn-sm">结果</a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
