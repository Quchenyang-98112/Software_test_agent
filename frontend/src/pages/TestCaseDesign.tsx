import React, { useState, useEffect, useRef } from 'react'
import { api } from '../services/api'
import type { StructuredTestCase, StructuredTestCaseCreate, TestPlan, RequirementDocument, TestPhase, Priority } from '../types'

const PHASE_LABELS: Record<string, string> = { unit: '单元测试', integration: '集成测试', system: '系统测试', acceptance: '验收测试' }
const PRIORITIES: Priority[] = ['P0', 'P1', 'P2', 'P3', 'P4']
const PHASES: TestPhase[] = ['unit', 'integration', 'system', 'acceptance']

export default function TestCaseDesignPage() {
  const [designs, setDesigns] = useState<{ id: string; case_count: number; updated_at: string }[]>([])
  const [cases, setCases] = useState<StructuredTestCase[]>([])
  const [currentDesignId, setCurrentDesignId] = useState('')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [thinking, setThinking] = useState('')
  const thinkingRef = useRef<HTMLPreElement>(null)

  // 筛选
  const [filterPhase, setFilterPhase] = useState('')
  const [filterPriority, setFilterPriority] = useState('')
  const [searchText, setSearchText] = useState('')

  // 生成表单
  const [requirements, setRequirements] = useState<RequirementDocument[]>([])
  const [plans, setPlans] = useState<TestPlan[]>([])
  const [sources, setSources] = useState<any[]>([])
  const [selectedReqIds, setSelectedReqIds] = useState<string[]>([])
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([])
  const [selectedPlanId, setSelectedPlanId] = useState('')
  const [totalCount, setTotalCount] = useState(50)
  const [generateRule, setGenerateRule] = useState(true)
  const [generateLLM, setGenerateLLM] = useState(true)
  const [constraints, setConstraints] = useState('')

  // 编辑用例弹窗
  const [editingCase, setEditingCase] = useState<StructuredTestCase | null>(null)
  const [editForm, setEditForm] = useState<StructuredTestCaseCreate>(emptyCaseForm())

  // 新增用例弹窗
  const [showAddForm, setShowAddForm] = useState(false)

  useEffect(() => { loadDesigns(); loadRefs() }, [])

  function emptyCaseForm(): StructuredTestCaseCreate {
    return {
      case_number: '', test_phase: 'unit', case_title: '', module: '',
      priority: 'P2', preconditions: '', test_steps: '', test_data: '',
      expected_result: '', test_type: 'http', method: 'GET', url: '',
      headers: {}, expected_status: 200, python_code: '',
    }
  }

  async function loadDesigns() {
    try {
      const res = await api.listTestCaseDesigns()
      setDesigns(res.data.designs)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function loadRefs() {
    try {
      const [reqRes, srcRes, planRes] = await Promise.all([
        api.listRequirements(), api.listSources(), api.listTestPlans(),
      ])
      setRequirements(reqRes.data.documents)
      setSources(srcRes.data.sources)
      setPlans(planRes.data.plans)
    } catch { /* ignore */ }
  }

  async function loadDesign(designId: string) {
    setLoading(true); setCurrentDesignId(designId)
    try {
      const res = await api.getTestCaseDesign(designId)
      setCases(res.data.cases)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
    finally { setLoading(false) }
  }

  async function handleGenerate() {
    setGenerating(true); setMessage(''); setThinking('')
    const req = {
      source_file_ids: selectedSourceIds, requirement_ids: selectedReqIds,
      test_plan_id: selectedPlanId, generate_rule: generateRule, generate_llm: generateLLM,
      constraints, total_count: totalCount,
    }
    api.generateTestCaseDesignStream(
      req,
      (data) => { setMessage(data.message) },
      (chunk) => {
        setThinking(prev => prev + chunk)
        thinkingRef.current?.scrollTo(0, thinkingRef.current.scrollHeight)
      },
      (result) => {
        setCases(result.cases); setGenerating(false)
        setMessage(`用例设计完成，共 ${result.total} 条`)
        loadDesigns()
      },
      (err) => { setMessage(`生成失败: ${err}`); setGenerating(false) },
      () => { setGenerating(false) },
    )
  }

  // 编辑
  function startEdit(c: StructuredTestCase) {
    setEditingCase(c)
    setEditForm({
      case_number: c.case_number, test_phase: c.test_phase, case_title: c.case_title,
      module: c.module, priority: c.priority, preconditions: c.preconditions,
      test_steps: c.test_steps, test_data: c.test_data, expected_result: c.expected_result,
      test_type: c.test_type, method: c.method, url: c.url,
      headers: c.headers, body: c.body, expected_status: c.expected_status,
      python_code: c.python_code,
    })
  }

  function startAdd() {
    setShowAddForm(true)
    setEditForm(emptyCaseForm())
  }

  async function saveEdit() {
    if (!editForm.case_title) { setMessage('用例标题必填'); return }
    try {
      if (editingCase && currentDesignId) {
        const res = await api.updateCase(currentDesignId, editingCase.id, editForm)
        setCases(prev => prev.map(c => c.id === editingCase.id ? res.data.case : c))
        setEditingCase(null)
        setMessage('更新成功')
      } else if (showAddForm && currentDesignId) {
        const res = await api.addCase(currentDesignId, editForm)
        setCases(prev => [...prev, res.data.case])
        setShowAddForm(false)
        setMessage('添加成功')
      } else if (!currentDesignId) {
        setMessage('请先选择一个用例设计')
      }
    } catch (e: any) { setMessage(`操作失败: ${e.message}`) }
  }

  async function handleDeleteCase(caseId: string) {
    if (!currentDesignId || !confirm('确定删除此用例？')) return
    try {
      await api.deleteCase(currentDesignId, caseId)
      setCases(prev => prev.filter(c => c.id !== caseId))
      setMessage('删除成功')
    } catch (e: any) { setMessage(`删除失败: ${e.message}`) }
  }

  // 筛选
  const filteredCases = cases.filter(c => {
    if (filterPhase && c.test_phase !== filterPhase) return false
    if (filterPriority && c.priority !== filterPriority) return false
    if (searchText) {
      const s = searchText.toLowerCase()
      return (c.case_number + c.case_title + c.module + c.expected_result).toLowerCase().includes(s)
    }
    return true
  })

  return (
    <div className="page-container">
      <h2>📊 用例设计编写</h2>
      <p className="section-desc">基于源码静态分析 + LLM 动态生成，输出结构化 9 列用例表格。支持自定义增删改查和下载。</p>
      {message && <div className={`api-message ${message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 生成区 */}
      <div className="section">
        <h3>⚙️ 用例生成设置</h3>
        <div className="card">
          <div className="form-row">
            <div className="form-group" style={{ flex: 1 }}>
              <label>需求文档</label>
              <div className="tag-list">
                {requirements.map(doc => (
                  <label key={doc.id} className={`tag ${selectedReqIds.includes(doc.id) ? 'tag-active' : ''}`}>
                    <input type="checkbox" checked={selectedReqIds.includes(doc.id)}
                      onChange={() => setSelectedReqIds(prev => prev.includes(doc.id) ? prev.filter(i => i !== doc.id) : [...prev, doc.id])} />
                    {doc.title}
                  </label>
                ))}
              </div>
            </div>
            <div className="form-group" style={{ flex: 1 }}>
              <label>源码文件</label>
              <div className="tag-list">
                {sources.map((s: any) => (
                  <label key={s.id} className={`tag ${selectedSourceIds.includes(s.id) ? 'tag-active' : ''}`}>
                    <input type="checkbox" checked={selectedSourceIds.includes(s.id)}
                      onChange={() => setSelectedSourceIds(prev => prev.includes(s.id) ? prev.filter(i => i !== s.id) : [...prev, s.id])} />
                    {s.filename}
                  </label>
                ))}
              </div>
            </div>
          </div>
          <div className="form-row">
            <div className="form-group" style={{ flex: 1 }}>
              <label>测试计划</label>
              <select value={selectedPlanId} onChange={(e) => setSelectedPlanId(e.target.value)}>
                <option value="">不选择</option>
                {plans.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}
              </select>
            </div>
            <div className="form-group" style={{ flex: 1 }}>
              <label>生成总数</label>
              <input type="number" value={totalCount} onChange={(e) => setTotalCount(Number(e.target.value))} min={10} max={200} />
            </div>
          </div>
          <div className="form-row">
            <label className="checkbox-label"><input type="checkbox" checked={generateRule} onChange={(e) => setGenerateRule(e.target.checked)} /> 规则引擎生成</label>
            <label className="checkbox-label"><input type="checkbox" checked={generateLLM} onChange={(e) => setGenerateLLM(e.target.checked)} /> LLM智能生成</label>
            <div className="form-group" style={{ flex: 2 }}>
              <input type="text" value={constraints} onChange={(e) => setConstraints(e.target.value)} placeholder="附加约束条件..." />
            </div>
          </div>
          <button className="btn btn-primary btn-lg" onClick={handleGenerate} disabled={generating} style={{ marginTop: 12, width: '100%' }}>
            {generating ? '🔄 正在生成用例...' : '🚀 生成用例设计'}
          </button>
          {thinking && (
            <div className="agent-thinking-box" style={{ marginTop: 16 }}>
              <div className="agent-thinking-header"><span>🧠</span><span>LLM思考过程</span></div>
              <pre ref={thinkingRef} className="agent-thinking-content" style={{ maxHeight: 250 }}>{thinking}</pre>
            </div>
          )}
        </div>
      </div>

      {/* 设计列表 & 用例表格 */}
      <div className="section">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <h3 style={{ margin: 0 }}>📋 用例设计列表 ({designs.length}) / 当前设计: {currentDesignId ? `${currentDesignId.slice(0, 8)}... (${cases.length}条)` : '未选择'}</h3>
          <div>
            {currentDesignId && (
              <>
                <button className="btn btn-sm btn-primary" onClick={startAdd} style={{ marginRight: 8 }}>+ 添加用例</button>
                <a href={api.downloadTestCaseDesignUrl(currentDesignId)} download className="btn btn-sm" style={{ marginRight: 8 }}>下载CSV</a>
              </>
            )}
            <button className="btn btn-sm" onClick={loadDesigns}>刷新</button>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '220px 1fr', gap: 16 }}>
          {/* 左侧设计列表 */}
          <div>
            {designs.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', color: '#999' }}>暂无生成记录</div>
            ) : (
              <div className="card" style={{ padding: 8 }}>
                {designs.map(d => (
                  <div key={d.id}
                    onClick={() => loadDesign(d.id)}
                    style={{
                      padding: '8px 12px', cursor: 'pointer', borderRadius: 4,
                      background: currentDesignId === d.id ? '#eef2ff' : undefined,
                      borderBottom: '1px solid #eee',
                    }}>
                    <div style={{ fontWeight: 500 }}>{d.id.slice(0, 8)}...</div>
                    <div style={{ fontSize: 12, color: '#666' }}>{d.case_count}条 | {new Date(d.updated_at).toLocaleDateString()}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 右侧用例表格 */}
          <div>
            {/* 筛选栏 */}
            <div className="form-row" style={{ marginBottom: 12 }}>
              <input type="text" placeholder="搜索用例编号/标题/模块..." value={searchText}
                onChange={(e) => setSearchText(e.target.value)} style={{ flex: 2 }} />
              <select value={filterPhase} onChange={(e) => setFilterPhase(e.target.value)}>
                <option value="">全部阶段</option>
                {PHASES.map(p => <option key={p} value={p}>{PHASE_LABELS[p]}</option>)}
              </select>
              <select value={filterPriority} onChange={(e) => setFilterPriority(e.target.value)}>
                <option value="">全部优先级</option>
                {PRIORITIES.map(p => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>

            {/* 表格 */}
            {filteredCases.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>请先生成或选择用例设计</div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table className="case-table">
                  <thead>
                    <tr>
                      <th>用例编号</th><th>阶段</th><th>用例标题</th><th>模块</th><th>优先级</th>
                      <th>前置条件</th><th>测试步骤</th><th>测试数据</th><th>预期结果</th>
                      <th>来源</th><th>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCases.map(c => (
                      <tr key={c.id}>
                        <td style={{ fontSize: 12 }}>{c.case_number}</td>
                        <td><span className={`badge phase-${c.test_phase}`}>{PHASE_LABELS[c.test_phase]}</span></td>
                        <td style={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={c.case_title}>{c.case_title}</td>
                        <td>{c.module}</td>
                        <td><span className={`badge priority-${c.priority.toLowerCase()}`}>{c.priority}</span></td>
                        <td style={{ maxWidth: 120, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={c.preconditions}>{c.preconditions}</td>
                        <td style={{ maxWidth: 150, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={c.test_steps}>{c.test_steps}</td>
                        <td>{c.test_data || '-'}</td>
                        <td style={{ maxWidth: 150, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={c.expected_result}>{c.expected_result}</td>
                        <td><span className="badge">{c.source}</span></td>
                        <td>
                          <button className="btn btn-sm" onClick={() => startEdit(c)} style={{ marginRight: 4 }}>编辑</button>
                          <button className="btn btn-sm btn-danger" onClick={() => handleDeleteCase(c.id)}>删除</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 编辑/新增弹窗 */}
      {(editingCase || showAddForm) && (
        <div className="modal-overlay" onClick={() => { setEditingCase(null); setShowAddForm(false) }}>
          <div className="modal" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 700, maxHeight: '90vh', overflowY: 'auto' }}>
            <h3>{editingCase ? '编辑用例' : '新增用例'}</h3>
            <div className="form-grid">
              <div className="form-group"><label>用例编号</label>
                <input value={editForm.case_number} onChange={(e) => setEditForm({ ...editForm, case_number: e.target.value })} /></div>
              <div className="form-group"><label>用例阶段</label>
                <select value={editForm.test_phase} onChange={(e) => setEditForm({ ...editForm, test_phase: e.target.value as TestPhase })}>
                  {PHASES.map(p => <option key={p} value={p}>{PHASE_LABELS[p]}</option>)}
                </select></div>
              <div className="form-group"><label>用例标题 *</label>
                <input value={editForm.case_title} onChange={(e) => setEditForm({ ...editForm, case_title: e.target.value })} required /></div>
              <div className="form-group"><label>模块</label>
                <input value={editForm.module} onChange={(e) => setEditForm({ ...editForm, module: e.target.value })} /></div>
              <div className="form-group"><label>优先级</label>
                <select value={editForm.priority} onChange={(e) => setEditForm({ ...editForm, priority: e.target.value as Priority })}>
                  {PRIORITIES.map(p => <option key={p} value={p}>{p}</option>)}
                </select></div>
              <div className="form-group"><label>前置条件</label>
                <textarea value={editForm.preconditions} onChange={(e) => setEditForm({ ...editForm, preconditions: e.target.value })} rows={2} /></div>
              <div className="form-group"><label>测试步骤</label>
                <textarea value={editForm.test_steps} onChange={(e) => setEditForm({ ...editForm, test_steps: e.target.value })} rows={3} /></div>
              <div className="form-group"><label>测试数据</label>
                <input value={editForm.test_data} onChange={(e) => setEditForm({ ...editForm, test_data: e.target.value })} /></div>
              <div className="form-group"><label>预期结果</label>
                <textarea value={editForm.expected_result} onChange={(e) => setEditForm({ ...editForm, expected_result: e.target.value })} rows={2} /></div>
              <div className="form-group"><label>测试类型</label>
                <select value={editForm.test_type} onChange={(e) => setEditForm({ ...editForm, test_type: e.target.value })}>
                  <option value="http">HTTP</option><option value="local_python">本地Python</option>
                </select></div>
              {editForm.test_type === 'http' && <>
                <div className="form-group"><label>HTTP方法</label>
                  <select value={editForm.method} onChange={(e) => setEditForm({ ...editForm, method: e.target.value })}>
                    <option value="GET">GET</option><option value="POST">POST</option>
                    <option value="PUT">PUT</option><option value="DELETE">DELETE</option>
                  </select></div>
                <div className="form-group"><label>URL</label>
                  <input value={editForm.url} onChange={(e) => setEditForm({ ...editForm, url: e.target.value })} /></div>
                <div className="form-group"><label>期望状态码</label>
                  <input type="number" value={editForm.expected_status} onChange={(e) => setEditForm({ ...editForm, expected_status: Number(e.target.value) })} /></div>
              </>}
            </div>
            <div style={{ marginTop: 16, display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
              <button className="btn" onClick={() => { setEditingCase(null); setShowAddForm(false) }}>取消</button>
              <button className="btn btn-primary" onClick={saveEdit}>保存</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
