import React, { useState, useEffect, useRef } from 'react'
import { api } from '../services/api'
import type { TestPlan, RequirementDocument } from '../types'

export default function TestPlanPage() {
  const [plans, setPlans] = useState<TestPlan[]>([])
  const [requirements, setRequirements] = useState<RequirementDocument[]>([])
  const [sources, setSources] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [selectedPlan, setSelectedPlan] = useState<TestPlan | null>(null)

  // 生成表单
  const [selectedReqIds, setSelectedReqIds] = useState<string[]>([])
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([])
  const [constraints, setConstraints] = useState('')
  const [testScope, setTestScope] = useState('全量功能测试')
  const [testStrategy, setTestStrategy] = useState('comprehensive')
  const [generating, setGenerating] = useState(false)
  const [thinking, setThinking] = useState('')
  const thinkingRef = useRef<HTMLPreElement>(null)

  useEffect(() => {
    loadData()
  }, [])

  async function loadData() {
    try {
      const [reqRes, srcRes, planRes] = await Promise.all([
        api.listRequirements(),
        api.listSources(),
        api.listTestPlans(),
      ])
      setRequirements(reqRes.data.documents)
      setSources(srcRes.data.sources)
      setPlans(planRes.data.plans)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function handleGenerate() {
    if (selectedReqIds.length === 0 && selectedSourceIds.length === 0) {
      setMessage('请至少选择一个需求文档或源码文件')
      return
    }
    setGenerating(true); setMessage(''); setThinking('')

    const req: any = {
      requirement_ids: selectedReqIds,
      source_file_ids: selectedSourceIds,
      constraints, test_scope: testScope,
      test_strategy: testStrategy, target_env: 'test',
    }

    api.generateTestPlanStream(
      req,
      (chunk) => {
        setThinking(prev => prev + chunk)
        thinkingRef.current?.scrollTo(0, thinkingRef.current.scrollHeight)
      },
      (plan) => {
        setPlans(prev => [plan, ...prev])
        setSelectedPlan(plan)
        setMessage('测试计划生成成功')
        setGenerating(false)
      },
      (err) => { setMessage(`生成失败: ${err}`); setGenerating(false) },
      () => { setGenerating(false) },
    )
  }

  async function handleDelete(planId: string) {
    if (!confirm('确定删除此测试计划？')) return
    try {
      await api.deleteTestPlan(planId)
      setMessage('删除成功')
      if (selectedPlan?.id === planId) setSelectedPlan(null)
      loadData()
    } catch (e: any) { setMessage(`删除失败: ${e.message}`) }
  }

  function toggleId(list: string[], id: string, setter: React.Dispatch<React.SetStateAction<string[]>>) {
    setter(prev => prev.includes(id) ? prev.filter(i => i !== id) : [...prev, id])
  }

  return (
    <div className="page-container">
      <h2>📝 测试计划编写</h2>
      <p className="section-desc">基于需求文档和源码，由 LLM 生成专业的测试计划书。设置约束条件以控制生成质量。</p>
      {message && <div className={`api-message ${message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 生成区域 */}
      <div className="section">
        <h3>⚙️ 生成条件设置</h3>
        <div className="card">
          {/* 需求文档选择 */}
          <div className="form-group">
            <label>选择需求文档（多选）</label>
            <div className="tag-list">
              {requirements.length === 0 ? <span style={{ color: '#999' }}>暂无需求文档</span> :
                requirements.map(doc => (
                  <label key={doc.id} className={`tag ${selectedReqIds.includes(doc.id) ? 'tag-active' : ''}`}>
                    <input type="checkbox" checked={selectedReqIds.includes(doc.id)}
                      onChange={() => toggleId(selectedReqIds, doc.id, setSelectedReqIds)} />
                    {doc.title}
                  </label>
                ))
              }
            </div>
          </div>

          {/* 源码选择 */}
          <div className="form-group">
            <label>选择源码文件（多选）</label>
            <div className="tag-list">
              {sources.length === 0 ? <span style={{ color: '#999' }}>暂无源码文件</span> :
                sources.map((s: any) => (
                  <label key={s.id} className={`tag ${selectedSourceIds.includes(s.id) ? 'tag-active' : ''}`}>
                    <input type="checkbox" checked={selectedSourceIds.includes(s.id)}
                      onChange={() => toggleId(selectedSourceIds, s.id, setSelectedSourceIds)} />
                    {s.filename}
                  </label>
                ))
              }
            </div>
          </div>

          {/* 约束条件 */}
          <div className="form-group">
            <label>测试范围</label>
            <textarea value={testScope} onChange={(e) => setTestScope(e.target.value)} rows={2}
              placeholder="如：全量功能测试、核心模块测试、API接口测试..." />
          </div>

          {/* 策略 */}
          <div className="form-row">
            <div className="form-group" style={{ flex: 1 }}>
              <label>测试策略</label>
              <select value={testStrategy} onChange={(e) => setTestStrategy(e.target.value)}>
                <option value="comprehensive">全面测试</option>
                <option value="risk_based">基于风险评估</option>
                <option value="functional">功能测试</option>
              </select>
            </div>
            <div className="form-group" style={{ flex: 2 }}>
              <label>附加约束条件</label>
              <input type="text" value={constraints} onChange={(e) => setConstraints(e.target.value)}
                placeholder="如：重点测试支付模块、性能指标要求≤200ms..." />
            </div>
          </div>

          <button className="btn btn-primary btn-lg" onClick={handleGenerate} disabled={generating}
            style={{ marginTop: 12, width: '100%' }}>
            {generating ? '🔄 LLM 正在生成测试计划书...' : '🚀 生成测试计划书'}
          </button>

          {/* 生成过程 */}
          {thinking && (
            <div className="agent-thinking-box" style={{ marginTop: 16 }}>
              <div className="agent-thinking-header">
                <span>🧠</span><span>LLM 生成过程</span>
                {generating && <span className="test-log-pulse" style={{ marginLeft: 'auto', fontSize: 12 }}>生成中</span>}
              </div>
              <pre ref={thinkingRef} className="agent-thinking-content" style={{ maxHeight: 300 }}>
                {thinking}
              </pre>
            </div>
          )}
        </div>
      </div>

      {/* 计划列表 */}
      <div className="section">
        <h3>📋 测试计划书列表 ({plans.length})</h3>
        {plans.length === 0 ? (
          <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>暂无测试计划，请先生成</div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: selectedPlan ? '1fr 1fr' : '1fr', gap: 16 }}>
            <table className="data-table">
              <thead><tr><th>标题</th><th>策略</th><th>生成时间</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                {plans.map(p => (
                  <tr key={p.id} style={{ background: selectedPlan?.id === p.id ? '#eef2ff' : undefined }}>
                    <td><a href="#" onClick={(e) => { e.preventDefault(); setSelectedPlan(p) }}>{p.title}</a></td>
                    <td>{p.test_strategy}</td>
                    <td>{new Date(p.generated_at).toLocaleString()}</td>
                    <td><span className={`badge ${p.status === 'draft' ? 'badge-warning' : 'badge-success'}`}>{p.status}</span></td>
                    <td>
                      <a href={api.downloadTestPlanUrl(p.id)} download className="btn btn-sm" style={{ marginRight: 8 }}>下载</a>
                      <button className="btn btn-sm btn-danger" onClick={() => handleDelete(p.id)}>删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 内容预览 */}
            {selectedPlan && (
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
                  <h4 style={{ margin: 0 }}>{selectedPlan.title}</h4>
                  <button className="btn btn-sm" onClick={() => setSelectedPlan(null)}>关闭</button>
                </div>
                <div className="doc-preview" style={{ maxHeight: 500, overflowY: 'auto', whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: 13, background: '#f8f9fa', padding: 12, borderRadius: 6 }}>
                  {selectedPlan.content.slice(0, 8000)}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
