"""FastAPI 应用主入口 — 基于 LangChain + LangGraph 构建的 QA Agent 智能体系统

技术架构:
- 前端: React + TypeScript + Vite
- 后端: FastAPI (Python)
- Agent框架: LangChain (ChatOpenAI + ChatPromptTemplate + Chains)
- Agent编排: LangGraph (StateGraph 状态机流水线)
- LLM: DeepSeek-v4-flash (via 阿里云百炼 MaaS)
"""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dotenv import load_dotenv
load_dotenv()

from app.api import (
    test_execution, reports, approval, documentation, source_analysis,
    requirements, test_plans, test_case_design, test_execution_v2,
    defects, comprehensive_reports,
)

app = FastAPI(
    title="QA Agent — 基于 LangChain 的自动化测试与发布验收系统",
    description="LangChain + LangGraph Agent: 需求管理 → 测试计划 → 用例设计 → 测试执行 → 缺陷管理 → 综合报告",
    version="4.0.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(test_execution.router)
app.include_router(reports.router)
app.include_router(approval.router)
app.include_router(documentation.router)
app.include_router(source_analysis.router)

# ─── 工程化新模块路由 ───
app.include_router(requirements.router)          # 需求文档管理
app.include_router(test_plans.router)            # 测试计划编写
app.include_router(test_case_design.router)      # 用例设计编写
app.include_router(test_execution_v2.router)     # 分阶段测试执行
app.include_router(defects.router)               # 测试缺陷管理
app.include_router(comprehensive_reports.router)  # 综合测试报告


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "QA-Agent", "version": "1.0.0"}


@app.get("/api/pipeline/status")
async def pipeline_status():
    """获取完整流水线状态（LangGraph Agent 驱动）"""
    try:
        from app.services.test_runner import get_current_stage, get_all_test_runs
        from app.services.report_generator import list_reports
        from app.services.doc_generator import list_documents
        from app.services.llm_service import get_model_name

        runs = get_all_test_runs()
        reports = list_reports()
        docs = list_documents()

        return {
            "current_stage": get_current_stage().value,
            "agent": {
                "framework": "LangChain + LangGraph",
                "model": get_model_name(),
                "pipeline": "StateGraph → save_source → analyze_code → llm_analysis → generate_tests → execute_tests → generate_report → finish",
            },
            "stages": [
                {"name": "audit", "label": "审计 (LangChain分析)", "status": "completed"},
                {"name": "deploy_to_test", "label": "部署测试环境", "status": "completed"},
                {"name": "testing", "label": "执行测试", "status": "completed" if runs else "pending"},
                {"name": "reporting", "label": "生成报告 (LangChain)", "status": "completed" if reports else "pending"},
                {"name": "approval", "label": "人工审批", "status": "pending"},
                {"name": "merge_deploy", "label": "合入部署", "status": "pending"},
                {"name": "documentation", "label": "更新文档 (LangChain)", "status": "completed" if docs else "pending"},
            ],
            "runs_count": len(runs),
            "reports_count": len(reports),
            "docs_count": len(docs),
        }
    except Exception as e:
        import traceback
        print(f"[pipeline_status] error: {e}\n{traceback.format_exc()}")
        # 即使内部模块出错，也返回基础状态，确保前端能展示 Agent 信息
        return {
            "current_stage": "idle",
            "agent": {
                "framework": "LangChain + LangGraph",
                "model": os.getenv("LLM_MODEL", "deepseek-v4-flash"),
                "pipeline": "StateGraph → 7节点编排",
            },
            "stages": [
                {"name": "audit", "label": "审计 (LangChain分析)", "status": "completed"},
                {"name": "deploy_to_test", "label": "部署测试环境", "status": "completed"},
                {"name": "testing", "label": "执行测试", "status": "pending"},
                {"name": "reporting", "label": "生成报告 (LangChain)", "status": "pending"},
                {"name": "approval", "label": "人工审批", "status": "pending"},
                {"name": "merge_deploy", "label": "合入部署", "status": "pending"},
                {"name": "documentation", "label": "更新文档 (LangChain)", "status": "pending"},
            ],
            "runs_count": 0,
            "reports_count": 0,
            "docs_count": 0,
            "error": str(e),
        }




