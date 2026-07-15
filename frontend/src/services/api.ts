const BASE_URL = '/api'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const isFormData = options?.body instanceof FormData
  const res = await fetch(`${BASE_URL}${url}`, {
    headers: isFormData ? undefined : { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  // 流水线
  getPipelineStatus: () =>
    request<{ current_stage: string; agent: { framework: string; model: string; pipeline: string }; stages: { name: string; label: string; status: string }[]; runs_count: number; reports_count: number; docs_count: number; error?: string }>('/pipeline/status'),

  // 测试执行
  runTests: (targetUrl: string = 'http://localhost:8000') =>
    request<{ success: boolean; message: string; data: { run_id: string; report_id: string; pass_rate: number; total: number; passed: number; failed: number; ready_for_approval: boolean } }>(
      `/tests/run?target_url=${encodeURIComponent(targetUrl)}`,
      { method: 'POST' }
    ),

  getTestRun: (runId: string) =>
    request<{ success: boolean; message: string; data: import('../types').TestRun }>(`/tests/${runId}`),

  listTestRuns: () =>
    request<{ success: boolean; message: string; data: { runs: import('../types').TestRun[] } }>('/tests/'),

  getCurrentStage: () =>
    request<{ success: boolean; message: string; data: { stage: string } }>('/tests/stage/current'),

  // 报告
  listReports: () =>
    request<{ success: boolean; message: string; data: { reports: import('../types').Report[] } }>('/reports/'),

  getReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: import('../types').Report }>(`/reports/${reportId}`),

  deleteReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: { report_id: string } }>(`/reports/${reportId}`, { method: 'DELETE' }),

  renameReport: (reportId: string, newName: string) =>
    request<{ success: boolean; message: string; data: import('../types').Report }>(`/reports/${reportId}/rename`, {
      method: 'PATCH',
      body: JSON.stringify({ name: newName }),
    }),

  // 审批
  approveRelease: (runId: string, approver: string = 'QA-Agent', comments: string = '') =>
    request<{ success: boolean; message: string; data: { approval: import('../types').ApprovalResponse; deployment: { status: string; branch: string; deployed_at: string }; documents: { dev_manual_id: string; user_guide_id: string } } }>(
      '/approval/approve',
      {
        method: 'POST',
        body: JSON.stringify({ run_id: runId, approver, comments }),
      }
    ),

  listApprovals: () =>
    request<{ success: boolean; message: string; data: { approvals: import('../types').ApprovalResponse[] } }>('/approval/'),

  // 文档
  generateDoc: (docType: 'dev_manual' | 'user_guide' | 'test_report', version: string = '1.0.0') =>
    request<{ success: boolean; message: string; data: import('../types').Document }>(
      '/docs/generate',
      {
        method: 'POST',
        body: JSON.stringify({ doc_type: docType, version }),
      }
    ),

  uploadDoc: (file: File, title?: string) => {
    const form = new FormData()
    form.append('file', file)
    if (title) form.append('title', title)
    return request<{ success: boolean; message: string; data: import('../types').Document }>('/docs/upload', {
      method: 'POST',
      body: form,
    })
  },

  listDocs: () =>
    request<{ success: boolean; message: string; data: { documents: import('../types').Document[] } }>('/docs/'),

  getDoc: (docId: string) =>
    request<{ success: boolean; message: string; data: import('../types').Document }>(`/docs/${docId}`),

  deleteDoc: (docId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/docs/${docId}`, { method: 'DELETE' }),

  // 源码分析
  uploadSource: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<{ success: boolean; message: string; data: { source: any; analysis: any; llm_analysis: any } }>('/source/upload', {
      method: 'POST',
      body: form,
    })
  },

  listSources: () =>
    request<{ success: boolean; message: string; data: { sources: any[] } }>('/source/'),

  getSourceAnalysis: (fileId: string) =>
    request<{ success: boolean; message: string; data: { source: any; analysis: any; llm_analysis: any } }>(`/source/analysis/${fileId}`),

  generateTestCases: (fileId: string, useLLM: boolean = true) =>
    request<{ success: boolean; message: string; data: { cases: any[]; rule_count: number; llm_count: number; thinking?: string } }>(
      `/source/generate-test-cases/${fileId}?use_llm=${useLLM}`,
      { method: 'POST' }
    ),

  /** SSE 流式生成测试用例 — 实时推送 Agent 思考过程 */
  generateTestCasesStream: (
    fileId: string,
    counts: { unit?: number; boundary?: number; integration?: number; security?: number; total?: number },
    onStage: (data: { stage: string; message: string; rule_count?: number }) => void,
    onThinkingChunk: (chunk: string) => void,
    onResult: (data: { thinking: string; cases: any[]; rule_count: number; llm_count: number; total: number }) => void,
    onError: (message: string) => void,
    onDone: () => void,
  ): AbortController => {
    const controller = new AbortController()
    const params = new URLSearchParams()
    if (counts.unit && counts.unit > 0) params.set('unit_count', String(counts.unit))
    if (counts.boundary && counts.boundary > 0) params.set('boundary_count', String(counts.boundary))
    if (counts.integration && counts.integration > 0) params.set('integration_count', String(counts.integration))
    if (counts.security && counts.security > 0) params.set('security_count', String(counts.security))
    if (counts.total && counts.total > 0) params.set('total_count', String(counts.total))
    const query = params.toString() ? `?${params.toString()}` : ''
    const url = `${BASE_URL}/source/generate-test-cases-stream/${fileId}${query}`

    fetch(url, {
      method: 'POST',
      headers: { 'Accept': 'text/event-stream' },
      signal: controller.signal,
    }).then(async (response) => {
      if (!response.ok) {
        const errText = await response.text().catch(() => 'Unknown error')
        onError(`HTTP ${response.status}: ${errText}`)
        onDone()
        return
      }

      const reader = response.body?.getReader()
      if (!reader) {
        onError('无法读取响应流')
        onDone()
        return
      }

      const decoder = new TextDecoder()
      let buffer = ''

      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''

          let currentEvent = ''
          for (const line of lines) {
            if (line.startsWith('event: ')) {
              currentEvent = line.slice(7).trim()
            } else if (line.startsWith('data: ') && currentEvent) {
              try {
                const data = JSON.parse(line.slice(6))
                switch (currentEvent) {
                  case 'stage':
                    onStage(data)
                    break
                  case 'thinking_chunk':
                    onThinkingChunk(data.chunk)
                    break
                  case 'result':
                    onResult(data)
                    break
                  case 'error':
                    onError(data.message)
                    break
                  case 'done':
                    onDone()
                    break
                }
              } catch (e) {
                console.warn('SSE parse error:', e)
              }
              currentEvent = ''
            }
          }
        }
        // 处理剩余 buffer
        if (buffer.trim()) {
          for (const line of buffer.split('\n')) {
            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6))
                if (data.message?.includes('完成')) {
                  onDone()
                }
              } catch { /* ignore */ }
            }
          }
        }
      } catch (e: any) {
        if (e.name !== 'AbortError') {
          onError(`SSE 连接中断: ${e.message}`)
          onDone()
        }
      }
    }).catch((e) => {
      if (e.name !== 'AbortError') {
        onError(`请求失败: ${e.message}`)
        onDone()
      }
    })

    return controller
  },

  runSourceTests: (fileId: string, targetUrl: string = 'http://localhost:8000') =>
    request<{ success: boolean; message: string; data: { run_id: string; report_id: string; pass_rate: number; total: number; passed: number; failed: number; ready_for_approval: boolean } }>(
      `/source/run-tests/${fileId}?target_url=${encodeURIComponent(targetUrl)}`,
      { method: 'POST' }
    ),

  healthCheck: () =>
    request<{ status: string }>('/health'),

  // ─────────── 需求文档管理 ───────────

  uploadRequirement: (file: File, title?: string, source: string = 'manual') => {
    const form = new FormData()
    form.append('file', file)
    if (title) form.append('title', title)
    form.append('source', source)
    return request<{ success: boolean; message: string; data: { document: import('../types').RequirementDocument } }>(
      '/requirements/upload',
      { method: 'POST', body: form },
    )
  },

  listRequirements: () =>
    request<{ success: boolean; message: string; data: { documents: import('../types').RequirementDocument[] } }>('/requirements/'),

  getRequirement: (docId: string) =>
    request<{ success: boolean; message: string; data: { document: import('../types').RequirementDocument } }>(`/requirements/${docId}`),

  deleteRequirement: (docId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/requirements/${docId}`, { method: 'DELETE' }),

  downloadRequirementUrl: (docId: string) => `${BASE_URL}/requirements/${docId}/download`,

  // ─────────── 测试计划 ───────────

  generateTestPlan: (req: import('../types').TestPlanGenerateRequest) =>
    request<{ success: boolean; message: string; data: { plan: import('../types').TestPlan } }>(
      '/test-plans/generate',
      { method: 'POST', body: JSON.stringify(req) },
    ),

  generateTestPlanStream: (
    req: import('../types').TestPlanGenerateRequest,
    onThinking: (chunk: string) => void,
    onResult: (plan: import('../types').TestPlan) => void,
    onError: (msg: string) => void,
    onDone: () => void,
  ): AbortController => {
    const controller = new AbortController()
    fetch(`${BASE_URL}/test-plans/generate-stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify(req),
      signal: controller.signal,
    }).then(async (resp) => {
      if (!resp.ok) { onError(`HTTP ${resp.status}`); onDone(); return }
      const reader = resp.body?.getReader()
      if (!reader) { onError('无法读取响应流'); onDone(); return }
      const decoder = new TextDecoder()
      let buffer = ''
      let currentEvent = ''
      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''
          for (const line of lines) {
            if (line.startsWith('event: ')) { currentEvent = line.slice(7).trim() }
            else if (line.startsWith('data: ') && currentEvent) {
              try {
                const data = JSON.parse(line.slice(6))
                switch (currentEvent) {
                  case 'thinking_chunk': onThinking(data.chunk); break
                  case 'result': onResult(data); break
                  case 'error': onError(data.message); break
                  case 'done': onDone(); break
                }
              } catch { /* ignore */ }
              currentEvent = ''
            }
          }
        }
      } catch (e: any) {
        if (e.name !== 'AbortError') { onError(e.message); onDone() }
      }
    }).catch((e) => { if (e.name !== 'AbortError') { onError(e.message); onDone() } })
    return controller
  },

  listTestPlans: () =>
    request<{ success: boolean; message: string; data: { plans: import('../types').TestPlan[] } }>('/test-plans/'),

  getTestPlan: (planId: string) =>
    request<{ success: boolean; message: string; data: { plan: import('../types').TestPlan } }>(`/test-plans/${planId}`),

  deleteTestPlan: (planId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/test-plans/${planId}`, { method: 'DELETE' }),

  downloadTestPlanUrl: (planId: string) => `${BASE_URL}/test-plans/${planId}/download`,

  // ─────────── 用例设计 ───────────

  generateTestCaseDesign: (req: {
    source_file_ids: string[]; requirement_ids: string[]; test_plan_id: string;
    generate_rule: boolean; generate_llm: boolean; constraints: string; total_count: number;
  }) =>
    request<{ success: boolean; message: string; data: import('../types').TestCaseDesignResult }>(
      '/test-case-design/generate',
      { method: 'POST', body: JSON.stringify(req) },
    ),

  generateTestCaseDesignStream: (
    req: any,
    onStage: (data: { stage: string; message: string }) => void,
    onThinking: (chunk: string) => void,
    onResult: (data: import('../types').TestCaseDesignResult) => void,
    onError: (msg: string) => void,
    onDone: () => void,
  ): AbortController => {
    const controller = new AbortController()
    fetch(`${BASE_URL}/test-case-design/generate-stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify(req),
      signal: controller.signal,
    }).then(async (resp) => {
      if (!resp.ok) { onError(`HTTP ${resp.status}`); onDone(); return }
      const reader = resp.body?.getReader()
      if (!reader) { onError('无法读取响应流'); onDone(); return }
      const decoder = new TextDecoder()
      let buffer = ''
      let currentEvent = ''
      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''
          for (const line of lines) {
            if (line.startsWith('event: ')) { currentEvent = line.slice(7).trim() }
            else if (line.startsWith('data: ') && currentEvent) {
              try {
                const data = JSON.parse(line.slice(6))
                switch (currentEvent) {
                  case 'stage': onStage(data); break
                  case 'thinking_chunk': onThinking(data.chunk); break
                  case 'result': onResult(data); break
                  case 'error': onError(data.message); break
                  case 'done': onDone(); break
                }
              } catch { /* ignore */ }
              currentEvent = ''
            }
          }
        }
      } catch (e: any) {
        if (e.name !== 'AbortError') { onError(e.message); onDone() }
      }
    }).catch((e) => { if (e.name !== 'AbortError') { onError(e.message); onDone() } })
    return controller
  },

  listTestCaseDesigns: () =>
    request<{ success: boolean; message: string; data: { designs: { id: string; case_count: number; updated_at: string }[] } }>('/test-case-design/'),

  getTestCaseDesign: (designId: string) =>
    request<{ success: boolean; message: string; data: { id: string; cases: import('../types').StructuredTestCase[]; updated_at: string } }>(`/test-case-design/${designId}`),

  deleteTestCaseDesign: (designId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/test-case-design/${designId}`, { method: 'DELETE' }),

  addCase: (designId: string, caseData: import('../types').StructuredTestCaseCreate) =>
    request<{ success: boolean; message: string; data: { case: import('../types').StructuredTestCase } }>(
      `/test-case-design/${designId}/cases`,
      { method: 'POST', body: JSON.stringify(caseData) },
    ),

  updateCase: (designId: string, caseId: string, caseData: import('../types').StructuredTestCaseCreate) =>
    request<{ success: boolean; message: string; data: { case: import('../types').StructuredTestCase } }>(
      `/test-case-design/${designId}/cases/${caseId}`,
      { method: 'PUT', body: JSON.stringify(caseData) },
    ),

  deleteCase: (designId: string, caseId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(
      `/test-case-design/${designId}/cases/${caseId}`,
      { method: 'DELETE' },
    ),

  downloadTestCaseDesignUrl: (designId: string) => `${BASE_URL}/test-case-design/${designId}/download`,

  // ─────────── 测试执行 ───────────

  runPhasedTestsStream: (
    req: { case_ids: string[]; phases: string[]; target_url: string },
    onLog: (log: import('../types').TestExecutionLog) => void,
    onResult: (result: import('../types').TestExecutionResult) => void,
    onStage: (data: { stage: string; message: string }) => void,
    onSummary: (run: import('../types').TestExecutionRun) => void,
    onError: (msg: string) => void,
    onDone: () => void,
  ): AbortController => {
    const controller = new AbortController()
    fetch(`${BASE_URL}/test-execution/run-stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify(req),
      signal: controller.signal,
    }).then(async (resp) => {
      if (!resp.ok) { onError(`HTTP ${resp.status}`); onDone(); return }
      const reader = resp.body?.getReader()
      if (!reader) { onError('无法读取响应流'); onDone(); return }
      const decoder = new TextDecoder()
      let buffer = ''
      let currentEvent = ''
      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''
          for (const line of lines) {
            if (line.startsWith('event: ')) { currentEvent = line.slice(7).trim() }
            else if (line.startsWith('data: ') && currentEvent) {
              try {
                const data = JSON.parse(line.slice(6))
                switch (currentEvent) {
                  case 'log': onLog(data); break
                  case 'result': onResult(data); break
                  case 'stage': onStage(data); break
                  case 'summary': onSummary(data); break
                  case 'error': onError(data.message); break
                  case 'done': onDone(); break
                }
              } catch { /* ignore */ }
              currentEvent = ''
            }
          }
        }
      } catch (e: any) {
        if (e.name !== 'AbortError') { onError(e.message); onDone() }
      }
    }).catch((e) => { if (e.name !== 'AbortError') { onError(e.message); onDone() } })
    return controller
  },

  listExecutionRuns: () =>
    request<{ success: boolean; message: string; data: { runs: import('../types').TestExecutionRun[] } }>('/test-execution/runs'),

  getExecutionRun: (runId: string) =>
    request<{ success: boolean; message: string; data: { run: import('../types').TestExecutionRun } }>(`/test-execution/runs/${runId}`),

  downloadExecutionLogUrl: (runId: string) => `${BASE_URL}/test-execution/runs/${runId}/logs/download`,
  downloadExecutionResultUrl: (runId: string) => `${BASE_URL}/test-execution/runs/${runId}/results/download`,

  // ─────────── 缺陷管理 ───────────

  generateDefectReport: (runId: string) =>
    request<{ success: boolean; message: string; data: { report: import('../types').DefectReport } }>(
      `/defects/generate/${runId}`,
      { method: 'POST' },
    ),

  listDefectReports: () =>
    request<{ success: boolean; message: string; data: { reports: import('../types').DefectReport[] } }>('/defects/'),

  getDefectReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: { report: import('../types').DefectReport } }>(`/defects/${reportId}`),

  deleteDefectReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/defects/${reportId}`, { method: 'DELETE' }),

  downloadDefectReportUrl: (reportId: string) => `${BASE_URL}/defects/${reportId}/download`,

  // ─────────── 综合测试报告 ───────────

  generateComprehensiveReport: () =>
    request<{ success: boolean; message: string; data: { report: import('../types').ComprehensiveReport } }>(
      '/comprehensive-reports/generate',
      { method: 'POST' },
    ),

  listComprehensiveReports: () =>
    request<{ success: boolean; message: string; data: { reports: import('../types').ComprehensiveReport[] } }>('/comprehensive-reports/'),

  getComprehensiveReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: { report: import('../types').ComprehensiveReport } }>(`/comprehensive-reports/${reportId}`),

  deleteComprehensiveReport: (reportId: string) =>
    request<{ success: boolean; message: string; data: { deleted_id: string } }>(`/comprehensive-reports/${reportId}`, { method: 'DELETE' }),

  downloadComprehensiveReportUrl: (reportId: string) => `${BASE_URL}/comprehensive-reports/${reportId}/download`,
}
