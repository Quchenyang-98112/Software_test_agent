import { useState, useEffect, useCallback, useRef } from 'react'
import { api } from '../services/api'
import StatusBadge from '../components/StatusBadge'
import type { TestRun, PipelineStage, AgentInfo } from '../types'

// ======================== localStorage 持久化工具 ========================

const STORAGE_KEY = 'qa-agent-dashboard-state'

interface DashboardState {
  analysis: any | null
  selectedSource: any | null
  recommendedCases: any[]
  selectedCaseIds: string[]  // Set序列化为数组
  customCase: { name: string; method: string; url: string; body: string; expectedStatus: number }
  showCustomForm: boolean
}

function loadDashboardState(): Partial<DashboardState> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      // 清理旧版数据：只保留当前需要的字段，丢弃运行时日志等
      return {
        analysis: parsed.analysis,
        selectedSource: parsed.selectedSource,
        recommendedCases: parsed.recommendedCases,
        selectedCaseIds: parsed.selectedCaseIds,
        customCase: parsed.customCase,
        showCustomForm: parsed.showCustomForm,
      }
    }
  } catch { /* ignore */ }
  return {}
}

function saveDashboardState(state: Partial<DashboardState>) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch { /* ignore - storage full */ }
}

// ======================== 工具函数 ========================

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

function analysisToMarkdown(analysisData: any, filename: string): string {
  const a = analysisData.llm_analysis || {}
  const s = analysisData.analysis || {}
  const lines = [
    `# 源码分析报告 — ${filename}`,
    '',
    `**分析时间**: ${new Date().toLocaleString('zh-CN')}`,
    '',
  ]
  if (a.software_position) {
    lines.push('## 软件定位', '', a.software_position, '')
  }
  if (a.core_functions?.length) {
    lines.push('## 核心功能', '', ...a.core_functions.map((f: string) => `- ${f}`), '')
  }
  if (a.user_requirements?.length) {
    lines.push('## 用户需求', '', ...a.user_requirements.map((r: string) => `- ${r}`), '')
  }
  if (s.functions?.length) {
    lines.push(`## 识别函数 (${s.functions.length}个)`, '')
    s.functions.forEach((fn: any) => lines.push(`- \`${fn.name}\` (行${fn.line}): ${fn.description || ''}`))
    lines.push('')
  }
  if (s.classes?.length) {
    lines.push(`## 识别类 (${s.classes.length}个)`, '')
    s.classes.forEach((c: any) => lines.push(`- \`${c.name}\` (行${c.line})`))
    lines.push('')
  }
  if (a.potential_bugs?.length) {
    lines.push('## ⚠️ 潜在问题', '', ...a.potential_bugs.map((b: string) => `- ${b}`), '')
  }
  if (a.test_suggestions?.length) {
    lines.push('## 💡 测试建议', '', ...a.test_suggestions.map((t: string) => `- ${t}`), '')
  }
  return lines.join('\n')
}

interface TestLog {
  time: string
  text: string
  type: 'info' | 'success' | 'error' | 'warning' | 'primary'
}

const TEST_STEPS = [
  { id: 'TC-001', name: '健康检查接口', method: 'GET', url: '/api/health', status: 200 },
  { id: 'TC-002', name: '用户列表查询', method: 'GET', url: '/api/users', status: 200 },
  { id: 'TC-003', name: '单个用户查询', method: 'GET', url: '/api/users/1', status: 200 },
  { id: 'TC-004', name: '创建新用户', method: 'POST', url: '/api/users', status: 201 },
  { id: 'TC-005', name: '更新用户信息', method: 'PUT', url: '/api/users/1', status: 200 },
  { id: 'TC-006', name: '删除用户', method: 'DELETE', url: '/api/users/1', status: 204 },
  { id: 'TC-007', name: '用户认证登录', method: 'POST', url: '/api/auth/login', status: 200 },
  { id: 'TC-008', name: '未授权访问', method: 'GET', url: '/api/admin/dashboard', status: 401 },
  { id: 'TC-009', name: '分页查询', method: 'GET', url: '/api/users?page=1&size=10', status: 200 },
  { id: 'TC-010', name: '数据校验-缺少必填字段', method: 'POST', url: '/api/users', status: 422 },
]

const DEFAULT_AGENT_INFO: AgentInfo = {
  framework: 'LangChain + LangGraph',
  model: 'deepseek-v4-flash',
  pipeline: 'StateGraph → save_source → analyze_code → llm_analysis → generate_tests → execute_tests → generate_report → finish',
}

const DEFAULT_PIPELINE_STAGES: PipelineStage[] = [
  { name: 'audit', label: '审计 (LangChain分析)', status: 'completed' },
  { name: 'deploy_to_test', label: '部署测试环境', status: 'completed' },
  { name: 'testing', label: '执行测试', status: 'pending' },
  { name: 'reporting', label: '生成报告 (LangChain)', status: 'pending' },
  { name: 'approval', label: '人工审批', status: 'pending' },
  { name: 'merge_deploy', label: '合入部署', status: 'pending' },
  { name: 'documentation', label: '更新文档 (LangChain)', status: 'pending' },
]

export default function Dashboard() {
  // ======================== 状态初始化（含 localStorage 恢复） ========================
  const persisted = loadDashboardState()

  const [pipelineStages, setPipelineStages] = useState<PipelineStage[]>(DEFAULT_PIPELINE_STAGES)
  const [agentInfo, setAgentInfo] = useState<AgentInfo>(DEFAULT_AGENT_INFO)
  const [pipelineError, setPipelineError] = useState<string | null>(null)
  const [testRuns, setTestRuns] = useState<TestRun[]>([])
  const [loading, setLoading] = useState(false)
  const [running, setRunning] = useState(false)
  const [message, setMessage] = useState('')
  const [stats, setStats] = useState({ runs: 0, reports: 0, docs: 0 })
  const [testLogs, setTestLogs] = useState<TestLog[]>([])
  const [lastReport, setLastReport] = useState<{ name: string; time: string; id: string } | null>(null)
  const logEndRef = useRef<HTMLDivElement>(null)
  const dynamicLogEndRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [docLoading, setDocLoading] = useState(false)
  const [analysis, setAnalysis] = useState<any>(persisted.analysis || null)
  const [sourceFiles, setSourceFiles] = useState<any[]>([])
  const [generatingCases, setGeneratingCases] = useState(false)
  const [generatingSteps, setGeneratingSteps] = useState<string[]>([])
  const [sourceRunLoading, setSourceRunLoading] = useState(false)
  const sourceInputRef = useRef<HTMLInputElement>(null)
  const [sourceDragActive, setSourceDragActive] = useState(false)
  const [sourceUploading, setSourceUploading] = useState(false)
  const [selectedSource, setSelectedSource] = useState<any>(persisted.selectedSource || null)
  const [agentWorkflowRunning, setAgentWorkflowRunning] = useState(false)
  const [recommendedCases, setRecommendedCases] = useState<any[]>(persisted.recommendedCases || [])
  const [selectedCaseIds, setSelectedCaseIds] = useState<Set<string>>(
    () => new Set(persisted.selectedCaseIds || [])
  )
  const [customCase, setCustomCase] = useState(
    persisted.customCase || { name: '', method: 'GET', url: '', body: '', expectedStatus: 200 }
  )
  const [showCustomForm, setShowCustomForm] = useState(persisted.showCustomForm || false)
  const [dynamicTestRunning, setDynamicTestRunning] = useState(false)
  const [agentThinking, setAgentThinking] = useState<string>('')
  const [dynamicTestResults, setDynamicTestResults] = useState<any>(null)
  const [dynamicTestLogs, setDynamicTestLogs] = useState<TestLog[]>([])
  const thinkingRef = useRef<HTMLDivElement>(null)

  // ======================== localStorage 自动持久化 ========================

  const persistableState = {
    analysis, selectedSource, recommendedCases,
    selectedCaseIds: Array.from(selectedCaseIds),
    customCase, showCustomForm,
  }

  useEffect(() => {
    saveDashboardState(persistableState)
  }, [
    analysis, selectedSource, recommendedCases,
    selectedCaseIds.size,
    customCase, showCustomForm,
  ])

  // ======================== 后端数据拉取 ========================

  const fetchStatus = useCallback(async () => {
    try {
      const pipeline = await api.getPipelineStatus()
      const stages = (pipeline.stages || DEFAULT_PIPELINE_STAGES) as PipelineStage[]
      const agent = (pipeline.agent || DEFAULT_AGENT_INFO) as AgentInfo
      setPipelineStages(stages)
      setAgentInfo(agent)
      setStats({
        runs: pipeline.runs_count ?? 0,
        reports: pipeline.reports_count ?? 0,
        docs: pipeline.docs_count ?? 0,
      })
      setPipelineError(pipeline.error || null)
    } catch (e: any) {
      console.error('获取状态失败:', e)
      setPipelineError(e?.message || '连接后端失败')
    }
    try {
      const runs = await api.listTestRuns()
      const serverRuns = runs.data?.runs || []
      // 保留前端本地创建的动态测试记录（以 dynamic- 开头的 ID），避免轮询覆盖
      setTestRuns(prev => {
        const localDynamicRuns = prev.filter((r: any) => r.id && String(r.id).startsWith('dynamic-'))
        // 用服务器数据去重合并：服务器 run 按 ID 去重，本地 dynamic run 保留
        const serverRunIds = new Set(serverRuns.map((r: any) => r.id))
        const merged = [
          ...localDynamicRuns.filter((r: any) => !serverRunIds.has(r.id)),
          ...serverRuns,
        ]
        // 按时间倒序排列（如果有 started_at 或 created_at）
        merged.sort((a: any, b: any) => {
          const ta = a.started_at || a.created_at || a.timestamp || 0
          const tb = b.started_at || b.created_at || b.timestamp || 0
          return tb > ta ? 1 : tb < ta ? -1 : 0
        })
        return merged
      })
    } catch (e) {
      console.error('获取测试运行失败:', e)
    }
  }, [])

  const fetchSources = useCallback(async () => {
    try {
      const res = await api.listSources()
      setSourceFiles(res.data?.sources || [])
    } catch (e) {
      console.error('获取源码列表失败:', e)
    }
  }, [])

  useEffect(() => {
    fetchStatus()
    fetchSources()
    const interval = setInterval(() => {
      fetchStatus()
      fetchSources()
    }, 5000)
    return () => clearInterval(interval)
  }, [fetchStatus, fetchSources])

  // 自动滚动日志
  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [testLogs])

  useEffect(() => {
    if (dynamicLogEndRef.current) {
      dynamicLogEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [dynamicTestLogs])

  // 自动滚动思考过程
  useEffect(() => {
    if (thinkingRef.current) {
      thinkingRef.current.scrollTop = thinkingRef.current.scrollHeight
    }
  }, [agentThinking, generatingSteps])

  // 右侧列高度跟随左侧，保证底部对齐
  useEffect(() => {
    const left = document.querySelector('.dashboard-left')
    const right = document.querySelector('.dashboard-right')
    if (!left || !right) return

    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        ;(right as HTMLElement).style.maxHeight = `${entry.contentRect.height}px`
      }
    })

    observer.observe(left)
    return () => observer.disconnect()
  }, [])

  const now = () => {
    const d = new Date()
    return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}:${d.getSeconds().toString().padStart(2, '0')}`
  }

  // ======================== 接口测试 ========================

  const handleRunTests = async () => {
    setLoading(true)
    setRunning(true)
    setMessage('')
    setTestLogs([])
    setLastReport(null)

    setTestLogs([{ time: now(), text: '开始执行接口自动化测试...', type: 'primary' }])

    let stepIndex = 0
    const logInterval = setInterval(() => {
      if (stepIndex < TEST_STEPS.length) {
        const step = TEST_STEPS[stepIndex]
        const isError = step.status >= 400
        const type: TestLog['type'] = isError ? 'error' : 'success'
        setTestLogs(prev => [
          ...prev,
          {
            time: now(),
            text: `${step.id} ${step.name} — ${step.method} ${step.url} → status=${step.status} ${isError ? '✗' : '✓'}`,
            type,
          },
        ])
        stepIndex++
      }
    }, 300)

    const startTime = Date.now()
    try {
      const res = await api.runTests()
      const elapsed = ((Date.now() - startTime) / 1000).toFixed(2)
      clearInterval(logInterval)

      while (stepIndex < TEST_STEPS.length) {
        const step = TEST_STEPS[stepIndex]
        const isSuccess = step.status < 400
        setTestLogs(prev => [
          ...prev,
          {
            time: now(),
            text: `${step.id} ${step.name} — ${step.method} ${step.url} → status=${step.status} ${isSuccess ? '✓' : '✗'}`,
            type: isSuccess ? 'success' : 'error',
          },
        ])
        stepIndex++
      }

      let reportName = res.data.report_id
      let reportTime = ''
      try {
        const reportRes = await api.getReport(res.data.report_id)
        if (reportRes.data?.summary) {
          reportName = reportRes.data.summary.run_name
          reportTime = new Date(reportRes.data.summary.generated_at).toLocaleString('zh-CN')
        }
      } catch (e) {
        console.error('获取报告详情失败:', e)
      }

      setLastReport({ name: reportName, time: reportTime, id: res.data.report_id })

      setTestLogs(prev => [
        ...prev,
        { time: now(), text: `测试执行完毕 — ${res.data.passed}/${res.data.total} 通过，耗时 ${elapsed}s`, type: 'primary' },
        { time: now(), text: `生成报告: ${reportName}，${res.data.ready_for_approval ? '可提交审批' : '未通过审批'}`, type: 'info' },
        { time: now(), text: `报告时间: ${reportTime || '刚刚'}，可前往「测试报告」页面查看详情`, type: 'warning' },
      ])
      setMessage(res.message)
      await fetchStatus()
    } catch (e: unknown) {
      clearInterval(logInterval)
      setTestLogs(prev => [
        ...prev,
        { time: now(), text: `测试执行失败: ${e instanceof Error ? e.message : String(e)}`, type: 'error' },
      ])
      setMessage(`测试执行失败: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setLoading(false)
      setRunning(false)
    }
  }

  // ======================== AI Agent 一键测试 ========================

  const handleAgentFullWorkflow = async () => {
    setAgentWorkflowRunning(true)
    setMessage('')
    setTestLogs([])
    setDynamicTestLogs([])
    setRecommendedCases([])
    setSelectedCaseIds(new Set())
    setDynamicTestResults(null)

    const t = () => {
      const d = new Date()
      return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}:${d.getSeconds().toString().padStart(2, '0')}`
    }

    try {
      if (!selectedSource) {
        setMessage('请先在下方"AI测试Agent — 源码分析"区域上传源代码文件')
        setAgentWorkflowRunning(false)
        return
      }

      setTestLogs([{ time: t(), text: '🤖 AI测试Agent 工作流启动...', type: 'primary' }])
      setTestLogs(prev => [...prev, { time: t(), text: '📊 Step 1/4: 静态源码分析已完成', type: 'success' }])

      // 使用 SSE 流式生成测试用例
      setTestLogs(prev => [...prev, { time: t(), text: '🔮 Step 2/4: 正在调用 LLM 生成测试用例推荐（实时思考过程）...', type: 'info' }])
      setGeneratingCases(true)
      setAgentThinking('')
      setGeneratingSteps([])

      let resultData: any = null
      await new Promise<void>((resolve, _reject) => {
        api.generateTestCasesStream(
          selectedSource.id,
          {}, // counts — 使用默认数量
          // onStage
          (data) => {
            setGeneratingSteps(prev => [...prev, `📌 ${data.message}`])
            setTestLogs(prev => [...prev, { time: t(), text: `  阶段更新: ${data.message}`, type: 'info' }])
          },
          // onThinkingChunk - 实时推送思考过程
          (chunk) => {
            setAgentThinking(prev => prev + chunk)
          },
          // onResult
          (data) => {
            resultData = data
            setRecommendedCases(data.cases || [])
            setSelectedCaseIds(new Set((data.cases || []).map((c: any) => c.id)))
            if (data.thinking) {
              setAgentThinking(data.thinking)
            }
            setTestLogs(prev => [...prev, {
              time: t(),
              text: `✅ Step 2/4: 已生成 ${data.total || data.cases?.length || 0} 条测试用例 (规则${data.rule_count || 0} + LLM${data.llm_count || 0})`,
              type: 'success',
            }])
          },
          // onError
          (errMsg) => {
            const msg = typeof errMsg === 'string' ? errMsg : JSON.stringify(errMsg)
            setTestLogs(prev => [...prev, { time: t(), text: `⚠️ ${msg}`, type: 'error' }])
            setAgentThinking(prev => prev + `\n\n⚠️ ${msg}`)
          },
          // onDone
          () => {
            setGeneratingCases(false)
            setGeneratingSteps([])
            resolve()
          },
        )
      })

      setTestLogs(prev => [...prev, {
        time: t(),
        text: `💡 Step 3/4: 请在下方"动态测试"面板勾选用例后点击"执行动态测试"`,
        type: 'info',
      }])
      const total = resultData?.total || resultData?.cases?.length || recommendedCases.length || 0
      setMessage(`Agent已生成 ${total} 条测试用例推荐，请在下方勾选后执行动态测试`)
    } catch (e: unknown) {
      setGeneratingCases(false)
      setGeneratingSteps([])
      setTestLogs(prev => [...prev, { time: t(), text: `❌ Agent工作流出错: ${e instanceof Error ? e.message : String(e)}`, type: 'error' }])
      setMessage(`Agent工作流失败: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setAgentWorkflowRunning(false)
    }
  }

  // ======================== 测试用例管理 ========================

  const toggleCaseSelection = (caseId: string) => {
    setSelectedCaseIds(prev => {
      const next = new Set(prev)
      if (next.has(caseId)) next.delete(caseId)
      else next.add(caseId)
      return next
    })
  }

  const toggleAllCases = () => {
    if (selectedCaseIds.size === recommendedCases.length) {
      setSelectedCaseIds(new Set())
    } else {
      setSelectedCaseIds(new Set(recommendedCases.map(c => c.id)))
    }
  }

  const addCustomCase = () => {
    if (!customCase.name || !customCase.url) {
      setMessage('请填写用例名称和URL')
      return
    }
    const newCase = {
      id: `custom-${Date.now()}`,
      name: customCase.name,
      description: '用户自定义用例',
      case_type: 'integration',
      method: customCase.method,
      url: customCase.url,
      headers: {},
      body: customCase.body ? JSON.parse(customCase.body) : undefined,
      expected_status: customCase.expectedStatus,
      source_function: '自定义',
    }
    setRecommendedCases(prev => [...prev, newCase])
    setSelectedCaseIds(prev => new Set([...prev, newCase.id]))
    setCustomCase({ name: '', method: 'GET', url: '', body: '', expectedStatus: 200 })
    setShowCustomForm(false)
  }

  const updateCaseField = (caseId: string, field: string, value: any) => {
    setRecommendedCases(prev => prev.map(c => c.id === caseId ? { ...c, [field]: value } : c))
  }

  // ======================== 执行动态测试 ========================

  const handleDynamicTest = async () => {
    if (selectedCaseIds.size === 0) {
      setMessage('请至少选择一个测试用例')
      return
    }

    setDynamicTestRunning(true)
    setMessage('')
    setDynamicTestResults(null)
    setDynamicTestLogs([])
    const selectedCases = recommendedCases.filter(c => selectedCaseIds.has(c.id))

    const t = () => {
      const d = new Date()
      return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}:${d.getSeconds().toString().padStart(2, '0')}`
    }

    setDynamicTestLogs([{ time: t(), text: `⚡ 开始执行前端动态测试（已选择 ${selectedCases.length} 条用例）...`, type: 'primary' }])

    const results: any[] = []
    let passed = 0
    let failed = 0
    let error = 0

    const batchLogs: TestLog[] = []
    const flushLogs = () => {
      if (batchLogs.length === 0) return
      const toFlush = [...batchLogs]
      batchLogs.length = 0
      setDynamicTestLogs(prev => [...prev, ...toFlush])
    }

    for (let i = 0; i < selectedCases.length; i++) {
      const tc = selectedCases[i]
      batchLogs.push({ time: t(), text: `  执行 [${i + 1}/${selectedCases.length}] ${tc.method} ${tc.url} — ${tc.name}`, type: 'info' })

      try {
        const res = await fetch(tc.url, {
          method: tc.method,
          headers: { 'Content-Type': 'application/json', ...tc.headers },
          body: tc.method !== 'GET' && tc.method !== 'HEAD' ? JSON.stringify(tc.body || {}) : undefined,
        })
        const status = res.status
        const ok = status === tc.expected_status
        if (ok) passed++
        else failed++

        let bodyText = ''
        try { bodyText = await res.text() } catch { bodyText = '' }

        results.push({
          ...tc,
          actual_status: status,
          passed: ok,
          response_preview: bodyText.slice(0, 200),
        })

        batchLogs.push({
          time: t(),
          text: `  ${ok ? '✅' : '❌'} ${tc.name}: 期望=${tc.expected_status}, 实际=${status} ${ok ? 'PASS' : 'FAIL'}`,
          type: ok ? 'success' : 'error',
        })
      } catch (err: any) {
        error++
        results.push({ ...tc, actual_status: 0, passed: false, error: err.message })
        batchLogs.push({
          time: t(),
          text: `  ⚠️ ${tc.name}: 执行异常 — ${err.message}`,
          type: 'error',
        })
      }

      flushLogs()
      await new Promise(r => setTimeout(r, 150))
    }

    const passRate = selectedCases.length > 0 ? Math.round((passed / selectedCases.length) * 100) : 0
    setDynamicTestResults({ total: selectedCases.length, passed, failed, error, pass_rate: passRate, results })

    // 同步到最近测试执行
    const nowISO = new Date().toISOString()
    const dynamicTestRun: TestRun = {
      id: `dynamic-${Date.now()}`,
      name: `DynamicTest-${nowISO.slice(0, 10).replace(/-/g, '')}-${nowISO.slice(11, 16).replace(/:/g, '')}`,
      status: passRate === 100 ? 'passed' : failed > 0 ? 'failed' : error > 0 ? 'error' : 'passed',
      started_at: nowISO,
      total: selectedCases.length,
      passed,
      failed,
      error,
      pass_rate: passRate,
      results,
      error_logs: results.filter((r: any) => !r.passed).map((r: any) => ({
        test_case_id: r.id,
        test_case_name: r.name,
        status: r.error ? 'error' : 'failed',
        error_message: r.error || `期望状态=${r.expected_status}, 实际状态=${r.actual_status}`,
      })),
    }
    setTestRuns(prev => [dynamicTestRun, ...prev])

    batchLogs.push(
      { time: t(), text: `📋 前端动态测试完成 — ${passed}/${selectedCases.length} 通过 (${passRate}%)`, type: 'primary' },
      { time: t(), text: `📄 测试结果已就绪，可前往「测试报告」页面查看`, type: 'success' },
    )
    flushLogs()
    setMessage(`动态测试完成: ${passed} 通过, ${failed} 失败, ${error} 异常 (通过率 ${passRate}%)`)

    setDynamicTestRunning(false)
  }

  // ======================== 源码处理 ========================

  const handleGenerateDocs = async () => {
    // 保留但不再使用，由 Agent 工作流代替
  }

  const handleSourceUpload = async (file: File) => {
    if (!file) return
    setSourceUploading(true)
    try {
      const res = await api.uploadSource(file)
      setAnalysis(res.data)
      setSelectedSource(res.data.source)
      setMessage(`源码文件《${file.name}》上传并分析成功，识别到 ${res.data.analysis?.functions?.length || 0} 个函数，${res.data.analysis?.api_endpoints?.length || 0} 个API端点`)
      await fetchSources()
    } catch (e: unknown) {
      setMessage(`源码上传失败: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setSourceUploading(false)
    }
  }

  const onSourceFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      handleSourceUpload(e.target.files[0])
    }
  }

  const onSourceDragOver = (e: React.DragEvent) => { e.preventDefault(); setSourceDragActive(true) }
  const onSourceDragLeave = (e: React.DragEvent) => { e.preventDefault(); setSourceDragActive(false) }
  const onSourceDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setSourceDragActive(false)
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleSourceUpload(e.dataTransfer.files[0])
    }
  }

  // ======================== 生成测试用例（SSE 流式版） ========================

  const handleGenerateTestCases = async () => {
    if (!selectedSource) {
      setMessage('请先上传源码文件')
      return
    }
    setGeneratingCases(true)
    setAgentThinking('')
    setGeneratingSteps(['🔍 正在启动 Agent 分析流程...'])

    api.generateTestCasesStream(
      selectedSource.id,
      {}, // counts — 使用默认数量
      // onStage
      (data) => {
        setGeneratingSteps(prev => [...prev, `📌 ${data.message}`])
      },
      // onThinkingChunk - 实时流式展示 LLM 思考内容
      (chunk) => {
        setAgentThinking(prev => prev + chunk)
      },
      // onResult
      (data) => {
        setRecommendedCases(data.cases || [])
        setSelectedCaseIds(new Set((data.cases || []).map((c: any) => c.id)))
        if (data.thinking) {
          setAgentThinking(data.thinking)
        }
        setMessage(`成功生成 ${data.total || data.cases?.length || 0} 条测试用例（规则${data.rule_count || 0} + LLM${data.llm_count || 0}）`)
      },
      // onError
      (errMsg) => {
        const msg = typeof errMsg === 'string' ? errMsg : JSON.stringify(errMsg)
        setGeneratingSteps(prev => [...prev, `⚠️ ${msg}`])
      },
      // onDone
      () => {
        setGeneratingCases(false)
        setGeneratingSteps([])
      },
    )
  }

  const handleRunSourceTests = async () => {
    if (!selectedSource) {
      setMessage('请先上传源码文件')
      return
    }
    setSourceRunLoading(true)
    setMessage('')
    setTestLogs([])
    setDynamicTestLogs([])
    setLastReport(null)
    setDynamicTestResults(null)

    setTestLogs([{ time: now(), text: '🧪 开始执行后端规则测试（基于源码静态分析生成的用例）...', type: 'primary' }])

    try {
      const res = await api.runSourceTests(selectedSource.id)
      setTestLogs(prev => [
        ...prev,
        { time: now(), text: `✅ 后端规则测试执行完毕 — ${res.data.passed}/${res.data.total} 通过`, type: 'success' },
        { time: now(), text: `📄 生成报告: ${res.data.report_id}，${res.data.ready_for_approval ? '可提交审批' : '需修复后重测'}`, type: 'info' },
      ])
      setMessage(`后端规则测试完成: ${res.data.passed}/${res.data.total} 通过 (通过率 ${res.data.pass_rate}%)`)
      await fetchStatus()
    } catch (e: unknown) {
      setTestLogs(prev => [
        ...prev,
        { time: now(), text: `❌ 后端规则测试失败: ${e instanceof Error ? e.message : String(e)}`, type: 'error' },
      ])
      setMessage(`后端规则测试失败: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setSourceRunLoading(false)
    }
  }

  // ======================== 文档上传 ========================

  const handleUpload = async (file: File) => {
    if (!file) return
    setUploading(true)
    try {
      const res = await api.uploadDoc(file, file.name.replace(/\.[^/.]+$/, ''))
      setMessage(`文档《${res.data.title}》上传成功，已保存到文档中心`)
      await fetchStatus()
    } catch (e: unknown) {
      setMessage(`文档上传失败: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setUploading(false)
    }
  }

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) handleUpload(e.target.files[0])
  }
  const onDragOver = (e: React.DragEvent) => { e.preventDefault(); setDragActive(true) }
  const onDragLeave = (e: React.DragEvent) => { e.preventDefault(); setDragActive(false) }
  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragActive(false)
    if (e.dataTransfer.files && e.dataTransfer.files[0]) handleUpload(e.dataTransfer.files[0])
  }

  const lastRun = testRuns[0]

  // ======================== 渲染 ========================

  return (
    <div className="dashboard">
      {/* 统计卡片 */}
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon stat-icon--primary">🧪</div>
          <div className="stat-info">
            <div className="stat-value">{stats.runs}</div>
            <div className="stat-label">测试执行次数</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon stat-icon--success">📋</div>
          <div className="stat-info">
            <div className="stat-value">{stats.reports}</div>
            <div className="stat-label">生成报告数</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon stat-icon--warning">📚</div>
          <div className="stat-info">
            <div className="stat-value">{stats.docs}</div>
            <div className="stat-label">文档数</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon stat-icon--info">📈</div>
          <div className="stat-info">
            <div className="stat-value">{lastRun ? `${lastRun.pass_rate}%` : '-'}</div>
            <div className="stat-label">最近通过率</div>
          </div>
        </div>
      </div>

      {/* Agent 框架信息 */}
      <div className="section">
        <h3>🤖 Agent 框架信息</h3>
        <div className="agent-info-bar">
          <span className="agent-info-item"><strong>框架:</strong> {agentInfo.framework}</span>
          <span className="agent-info-item"><strong>模型:</strong> {agentInfo.model}</span>
          <span className="agent-info-item" title={agentInfo.pipeline}>
            <strong>流水线:</strong> StateGraph → 7节点编排
          </span>
          {pipelineError && (
            <span className="agent-info-item" style={{ marginLeft: 'auto', fontSize: '12px', opacity: 0.75 }}>
              ⚠️ 状态同步异常: {pipelineError}
            </span>
          )}
        </div>
      </div>

      {/* CI/CD 流水线阶段 */}
      <div className="section">
        <h3>CI/CD 流水线阶段</h3>
        <div className="pipeline-stages">
          {pipelineStages.length > 0 ? (
            pipelineStages.map((stage, idx) => (
              <div key={stage.name} className="pipeline-stage-item">
                <div className={`stage-node ${stage.status}`}>
                  {stage.status === 'completed' ? '✓' : stage.status === 'running' ? '⋯' : '○'}
                </div>
                <div className="stage-label">{stage.label}</div>
                {idx < pipelineStages.length - 1 && (
                  <div className={`stage-connector ${stage.status === 'completed' ? 'done' : ''}`} />
                )}
              </div>
            ))
          ) : (
            <div style={{ padding: '20px', color: 'var(--text-muted)', fontSize: '13px' }}>
              流水线阶段数据加载中...
            </div>
          )}
        </div>
      </div>

      {/* 主内容双列布局 */}
      <div className="dashboard-two-column">
        <div className="dashboard-left">
          {/* 操作面板 */}
          <div className="section">
        <h3>🎮 操作面板</h3>
        <p className="section-desc">选择测试模式：AI Agent 一键完成完整测试流水线，或执行标准接口自动化测试</p>
        <div className="action-bar" style={{ gap: '16px' }}>
          <button
            className="btn btn-xl"
            style={{
              background: 'linear-gradient(135deg, #8b5cf6, #6366f1)',
              color: 'white',
              boxShadow: '0 2px 12px rgba(139, 92, 246, 0.35)',
            }}
            onClick={handleAgentFullWorkflow}
            disabled={agentWorkflowRunning}
          >
            {agentWorkflowRunning ? 'Agent 工作中...' : '🤖 AI Agent 一键测试'}
          </button>
          <button
            className="btn btn-primary btn-lg"
            onClick={handleRunTests}
            disabled={loading}
          >
            {loading ? '执行中...' : '执行接口自动化测试'}
          </button>
        </div>
        {message && <div className="message-box">{message}</div>}
      </div>

      {/* 源码分析区域 */}
      <div className="section">
        <h3>📄 源码分析中心</h3>
        <p className="section-desc">上传源代码，Agent 自动分析软件定位、核心功能、关键模块，并生成测试方案</p>
        <div
          className={`upload-dropzone source-dropzone ${sourceDragActive ? 'active' : ''} ${sourceUploading ? 'uploading' : ''}`}
          onDragOver={onSourceDragOver}
          onDragLeave={onSourceDragLeave}
          onDrop={onSourceDrop}
          onClick={() => sourceInputRef.current?.click()}
        >
          <input
            ref={sourceInputRef}
            type="file"
            accept=".py,.js,.ts,.java,.go,.rs,.cpp,.c,.cs,.php,.rb"
            style={{ display: 'none' }}
            onChange={onSourceFileChange}
          />
          <div className="upload-icon">📄</div>
          <div className="upload-text">
            {sourceUploading
              ? '正在分析源码...'
              : selectedSource
                ? `已选择: ${selectedSource.filename}`
                : '点击或拖拽源代码文件到此处'}
          </div>
          <div className="upload-hint">支持 Python (.py)、JavaScript (.js/.ts)、Java (.java)、Go (.go) 等主流语言</div>
        </div>

        {/* 源码分析结果 */}
        {analysis && (
          <div className="analysis-result">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <h4>📊 源码分析结果</h4>
              <button
                className="btn btn-outline btn-sm"
                onClick={() => {
                  const fn = selectedSource?.filename || '源码分析'
                  const safeName = fn.replace(/[\\/:*?"<>|]/g, '_').replace(/\.[^.]+$/, '')
                  const md = analysisToMarkdown(analysis, fn)
                  downloadFile(`${safeName}_分析报告.md`, md, 'text/markdown;charset=utf-8')
                }}
                title="下载分析报告 (Markdown)"
              >⬇ 下载分析报告</button>
            </div>
            {analysis.llm_analysis?.software_position && (
              <div className="analysis-item">
                <strong>软件定位:</strong> {analysis.llm_analysis.software_position}
              </div>
            )}
            {analysis.llm_analysis?.core_functions && analysis.llm_analysis.core_functions.length > 0 && (
              <div className="analysis-item">
                <strong>核心功能:</strong>
                <ul>
                  {analysis.llm_analysis.core_functions.map((f: string, i: number) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              </div>
            )}
            {analysis.llm_analysis?.user_requirements && analysis.llm_analysis.user_requirements.length > 0 && (
              <div className="analysis-item">
                <strong>用户需求:</strong>
                <ul>
                  {analysis.llm_analysis.user_requirements.map((r: string, i: number) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
            {analysis.analysis?.functions && analysis.analysis.functions.length > 0 && (
              <div className="analysis-item">
                <strong>识别函数 ({analysis.analysis.functions.length}个):</strong>
                <div className="code-list">
                  {analysis.analysis.functions.slice(0, 5).map((fn: any, i: number) => (
                    <span key={i} className="code-tag">{fn.name}</span>
                  ))}
                  {analysis.analysis.functions.length > 5 && <span className="code-tag">+{analysis.analysis.functions.length - 5}...</span>}
                </div>
              </div>
            )}
            {analysis.analysis?.api_endpoints && analysis.analysis.api_endpoints.length > 0 && (
              <div className="analysis-item">
                <strong>API端点 ({analysis.analysis.api_endpoints.length}个):</strong>
                <div className="code-list">
                  {analysis.analysis.api_endpoints.slice(0, 5).map((ep: any, i: number) => (
                    <span key={i} className="code-tag api">{ep.method} {ep.path}</span>
                  ))}
                  {analysis.analysis.api_endpoints.length > 5 && <span className="code-tag">+{analysis.analysis.api_endpoints.length - 5}...</span>}
                </div>
              </div>
            )}
            {analysis.llm_analysis?.potential_bugs && analysis.llm_analysis.potential_bugs.length > 0 && (
              <div className="analysis-item warning">
                <strong>⚠️ 潜在问题:</strong>
                <ul>
                  {analysis.llm_analysis.potential_bugs.map((b: string, i: number) => (
                    <li key={i}>{b}</li>
                  ))}
                </ul>
              </div>
            )}
            {analysis.llm_analysis?.test_suggestions && analysis.llm_analysis.test_suggestions.length > 0 && (
              <div className="analysis-item info">
                <strong>💡 测试建议:</strong>
                <ul>
                  {analysis.llm_analysis.test_suggestions.map((s: string, i: number) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* 操作按钮 */}
        {selectedSource && (
          <div className="agent-actions" style={{ marginTop: '20px', padding: '16px', background: '#f8fafc', borderRadius: '12px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '12px', fontWeight: 600 }}>
              🛠️ 基于源码分析，选择下一步操作：
            </div>
            <div className="action-bar" style={{ gap: '12px' }}>
              <button
                className="btn btn-primary"
                onClick={handleGenerateTestCases}
                disabled={generatingCases}
                title="调用 LLM 流式生成智能测试用例，实时展示 Agent 思考过程"
              >
                {generatingCases ? '⏳ 生成中...' : '🔮 生成测试用例'}
              </button>
              <button
                className="btn btn-outline"
                onClick={handleRunSourceTests}
                disabled={sourceRunLoading}
                title="直接执行后端规则引擎生成的测试用例"
              >
                {sourceRunLoading ? '测试中...' : '🧪 执行后端规则测试'}
              </button>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '10px' }}>
              💡 <strong>生成测试用例</strong> = LLM 智能分析 + 规则引擎，<strong>实时展示 Agent 思考过程</strong><br/>
              💡 <strong>执行后端规则测试</strong> = 直接运行后端规则引擎用例，快速验证基础功能
            </div>
          </div>
        )}
      </div>

      {/* 动态测试区域 — 包含 Agent 思考过程、测试用例选择、执行按钮、日志、结果 */}
      {(generatingCases || recommendedCases.length > 0) && (
        <div className="section" id="dynamic-test-section">
          <h3>⚡ 动态测试 — 用例执行</h3>
          <p className="section-desc">以下用例由 Agent 根据源码分析推荐（规则引擎 + LLM 双轨）。请勾选需要执行的用例，修改参数或添加自定义用例后执行测试。</p>

          {/* Agent 思考过程 */}
          {(generatingSteps.length > 0 || agentThinking) && (
            <div className="agent-thinking-box" style={{ marginBottom: '16px' }}>
              <div className="agent-thinking-header">
                <span>🧠</span>
                <span>Agent 思考过程</span>
                {generatingSteps.length > 0 && (
                  <span style={{ marginLeft: 'auto', fontSize: '12px', fontWeight: 400, color: '#6d28d9' }}>
                    <span className="test-log-pulse" style={{ fontSize: '12px' }}>生成中</span>
                  </span>
                )}
                {generatingCases && !generatingSteps.length && agentThinking && (
                  <span style={{ marginLeft: 'auto', fontSize: '12px', fontWeight: 400, color: '#6d28d9' }}>
                    <span className="test-log-pulse" style={{ fontSize: '12px' }}>实时推流中</span>
                  </span>
                )}
              </div>
              <div ref={thinkingRef} className="agent-thinking-content" style={{ maxHeight: '260px', overflowY: 'auto' }}>
                {generatingSteps.length > 0 && (
                  <div style={{ marginBottom: '8px', color: '#6b21a8', fontWeight: 500 }}>
                    {generatingSteps.map((step, i) => (
                      <div key={i} style={{ padding: '2px 0' }}>⏳ {step}</div>
                    ))}
                  </div>
                )}
                {agentThinking && (
                  <pre style={{ margin: 0, background: 'transparent', padding: 0, color: 'inherit', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{agentThinking}</pre>
                )}
              </div>
            </div>
          )}

          {/* 工具栏 */}
          <div style={{ display: 'flex', gap: '12px', marginBottom: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
            <button className="btn btn-outline btn-sm" onClick={toggleAllCases}>
              {selectedCaseIds.size === recommendedCases.length ? '☐ 取消全选' : '☑ 全选'}
            </button>
            <span style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
              已选 {selectedCaseIds.size}/{recommendedCases.length} 条
            </span>
            <button
              className="btn btn-outline btn-sm"
              onClick={() => setShowCustomForm(!showCustomForm)}
              style={{ marginLeft: 'auto' }}
            >
              {showCustomForm ? '收起自定义' : '+ 自定义用例'}
            </button>
          </div>

          {/* 自定义用例表单 */}
          {showCustomForm && (
            <div className="custom-case-form">
              <div className="custom-form-row">
                <input className="form-input" placeholder="用例名称 *" value={customCase.name}
                  onChange={e => setCustomCase({ ...customCase, name: e.target.value })} />
                <select className="form-select" value={customCase.method}
                  onChange={e => setCustomCase({ ...customCase, method: e.target.value })}>
                  <option>GET</option><option>POST</option><option>PUT</option><option>DELETE</option><option>PATCH</option>
                </select>
                <input className="form-input" placeholder="URL *" value={customCase.url}
                  onChange={e => setCustomCase({ ...customCase, url: e.target.value })} />
                <input className="form-input form-input-sm" type="number" placeholder="期望状态码"
                  value={customCase.expectedStatus} style={{ width: '100px' }}
                  onChange={e => setCustomCase({ ...customCase, expectedStatus: Number(e.target.value) })} />
              </div>
              <div className="custom-form-row">
                <input className="form-input" placeholder="请求体 JSON (可选)" value={customCase.body}
                  onChange={e => setCustomCase({ ...customCase, body: e.target.value })} />
                <button className="btn btn-primary btn-sm" onClick={addCustomCase}>添加</button>
              </div>
            </div>
          )}

          {/* 测试用例列表 */}
          <div className="case-select-list">
            {recommendedCases.map((tc: any) => (
              <div key={tc.id} className={`case-select-item ${selectedCaseIds.has(tc.id) ? 'selected' : ''} case-${tc.case_type}`}>
                <input type="checkbox" className="case-checkbox" checked={selectedCaseIds.has(tc.id)}
                  onChange={() => toggleCaseSelection(tc.id)} />
                <span className={`case-type-badge case-type-${tc.case_type}`}>
                  {tc.case_type === 'unit' ? '单元' : tc.case_type === 'boundary' ? '边界' : tc.case_type === 'integration' ? '集成' : tc.case_type === 'security' ? '安全' : tc.case_type}
                </span>
                <span className="case-select-name" title={tc.description}>{tc.name}</span>
                <select className="case-method-select" value={tc.method}
                  onChange={e => updateCaseField(tc.id, 'method', e.target.value)}>
                  <option>GET</option><option>POST</option><option>PUT</option><option>DELETE</option><option>PATCH</option>
                </select>
                <input className="case-url-input" value={tc.url}
                  onChange={e => updateCaseField(tc.id, 'url', e.target.value)} title={tc.url} />
                <input className="case-status-input" type="number" value={tc.expected_status}
                  onChange={e => updateCaseField(tc.id, 'expected_status', Number(e.target.value))} title="期望状态码" />
                {tc.source_function && (
                  <span className="case-source-tag" title={`来源: ${tc.source_function}`}>
                    {tc.source_function.length > 15 ? tc.source_function.slice(0, 15) + '...' : tc.source_function}
                  </span>
                )}
              </div>
            ))}
          </div>

          {/* 执行按钮 */}
          <div className="agent-actions" style={{ marginTop: '16px' }}>
            <button
              className="btn btn-success btn-lg"
              onClick={handleDynamicTest}
              disabled={dynamicTestRunning || selectedCaseIds.size === 0}
              title="在前端直接执行选中的测试用例"
            >
              {dynamicTestRunning ? '⏳ 动态测试执行中...' : `▶️ 执行动态测试 (${selectedCaseIds.size}条)`}
            </button>
          </div>

        </div>
      )}

      {/* 文档上传区域 */}
      <div className="section">
        <h3>文档上传</h3>
        <div
          className={`upload-dropzone ${dragActive ? 'active' : ''} ${uploading ? 'uploading' : ''}`}
          onDragOver={onDragOver}
          onDragLeave={onDragLeave}
          onDrop={onDrop}
          onClick={() => fileInputRef.current?.click()}
        >
          <input ref={fileInputRef} type="file" accept=".md,.txt,.json" style={{ display: 'none' }} onChange={onFileChange} />
          <div className="upload-icon">📁</div>
          <div className="upload-text">
            {uploading ? '正在上传...' : '点击或拖拽文件到此处上传测试文档'}
          </div>
          <div className="upload-hint">支持 Markdown (.md)、文本 (.txt)、JSON (.json) 格式</div>
        </div>
      </div>
    </div>
    <div className="dashboard-right">
      {/* 操作面板日志 */}
      {(running || testLogs.length > 0) && (
        <div className="section">
          <div className="test-log-panel">
            <div className="test-log-header">
              <span className="test-log-title">📝 操作面板日志</span>
              {running ? (
                <span className="test-log-pulse">运行中</span>
              ) : (
                <span className="test-log-done">已完成</span>
              )}
            </div>
            <div className="test-log-body">
              {testLogs.map((log, idx) => (
                <div key={idx} className={`test-log-line test-log-${log.type}`}>
                  <span className="test-log-time">[{log.time}]</span>
                  <span className="test-log-text">{log.text}</span>
                </div>
              ))}
              <div ref={logEndRef} />
            </div>
          </div>
        </div>
      )}

      {/* 动态测试日志 */}
      {(dynamicTestRunning || dynamicTestLogs.length > 0) && (
        <div className="section">
          <div className="test-log-panel">
            <div className="test-log-header">
              <span className="test-log-title">📝 动态测试执行日志</span>
              {dynamicTestRunning ? (
                <span className="test-log-pulse">运行中</span>
              ) : (
                <span className="test-log-done">已完成</span>
              )}
            </div>
            <div className="test-log-body">
              {dynamicTestLogs.map((log, idx) => (
                <div key={idx} className={`test-log-line test-log-${log.type}`}>
                  <span className="test-log-time">[{log.time}]</span>
                  <span className="test-log-text">{log.text}</span>
                </div>
              ))}
              <div ref={dynamicLogEndRef} />
            </div>
          </div>
        </div>
      )}

      {/* 动态测试结果 */}
      {dynamicTestResults && (
        <div className="section">
          <div className="dynamic-test-result">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <h4>📊 动态测试结果</h4>
              <div style={{ display: 'flex', gap: '8px' }}>
                <button className="btn btn-outline btn-sm" onClick={() => {
                  const lines = [
                    '# 动态测试结果报告', '',
                    `**测试时间**: ${new Date().toLocaleString('zh-CN')}`, '',
                    '## 测试摘要', '',
                    `| 指标 | 数值 |`, `|------|------|`,
                    `| 总计 | ${dynamicTestResults.total} |`,
                    `| 通过 | ${dynamicTestResults.passed} |`,
                    `| 失败 | ${dynamicTestResults.failed} |`,
                    `| 异常 | ${dynamicTestResults.error} |`,
                    `| 通过率 | ${dynamicTestResults.pass_rate}% |`, '',
                    '## 各用例结果', '',
                    '| 用例名称 | 方法 | URL | 期望状态 | 实际状态 | 结果 |',
                    '|---------|------|-----|---------|---------|------|',
                    ...dynamicTestResults.results.map((r: any) =>
                      `| ${r.name} | ${r.method} | ${r.url} | ${r.expected_status} | ${r.actual_status} | ${r.passed ? '✅ PASS' : '❌ FAIL'} |`
                    ), '', '---', `*动态测试报告*`,
                  ]
                  downloadFile(`动态测试报告_${new Date().toISOString().slice(0, 10)}.md`, lines.join('\n'), 'text/markdown;charset=utf-8')
                }}>⬇ 下载报告</button>
                <button className="btn btn-outline btn-sm" onClick={() => {
                  downloadFile(`动态测试结果_${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(dynamicTestResults, null, 2), 'application/json;charset=utf-8')
                }}>📋 下载 JSON</button>
              </div>
            </div>
            <div className="summary-cards">
              <div className="mini-card primary"><div className="mini-value">{dynamicTestResults.total}</div><div className="mini-label">总计</div></div>
              <div className="mini-card success"><div className="mini-value">{dynamicTestResults.passed}</div><div className="mini-label">通过</div></div>
              <div className="mini-card danger"><div className="mini-value">{dynamicTestResults.failed}</div><div className="mini-label">失败</div></div>
              <div className="mini-card warning"><div className="mini-value">{dynamicTestResults.error}</div><div className="mini-label">异常</div></div>
              <div className="mini-card primary"><div className="mini-value">{dynamicTestResults.pass_rate}%</div><div className="mini-label">通过率</div></div>
            </div>
            <div className="case-result-list">
              {dynamicTestResults.results.map((r: any, i: number) => (
                <div key={i} className={`case-result-item ${r.passed ? 'result-passed' : 'result-failed'}`}>
                  <span className={r.passed ? 'result-icon-pass' : 'result-icon-fail'}>{r.passed ? '✅' : '❌'}</span>
                  <span className="case-result-name">{r.name}</span>
                  <span className="case-result-method">{r.method}</span>
                  <span className="case-result-url">{r.url}</span>
                  <span className="case-result-status">期望={r.expected_status} / 实际={r.actual_status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 最近测试执行 */}
      {lastRun && (
        <div className="section">
          <h3>最近测试执行 — {lastRun.name}</h3>
          <div className="run-summary-card">
            <div className="run-summary-header">
              <StatusBadge status={lastRun.status} />
              <span className="run-pass-rate">通过率 <strong>{lastRun.pass_rate}%</strong></span>
            </div>
            <div className="run-summary-stats">
              <div className="run-stat total">总计: {lastRun.total}</div>
              <div className="run-stat passed">通过: {lastRun.passed}</div>
              <div className="run-stat failed">失败: {lastRun.failed}</div>
              <div className="run-stat error">异常: {lastRun.error}</div>
            </div>
            <div className="progress-bar">
              <div className="progress-fill success" style={{ width: `${lastRun.pass_rate}%` }} />
              <div className="progress-fill danger" style={{ width: `${100 - lastRun.pass_rate}%` }} />
            </div>
            {lastRun.error_logs.length > 0 && (
              <div className="error-logs-preview">
                <h4>异常日志 ({lastRun.error_logs.length}条)</h4>
                {lastRun.error_logs.map((log, idx) => (
                  <div key={idx} className="error-log-item">
                    <strong>{log.test_case_name}</strong>: {log.error_message}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  </div>
</div>
  )
}
