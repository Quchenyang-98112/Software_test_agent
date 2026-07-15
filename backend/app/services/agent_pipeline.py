"""LangGraph Agent 流水线 — QA 智能体的核心编排引擎

基于 LangGraph StateGraph 构建完整的测试 Agent 工作流:
  源码上传 → 代码分析 → 测试用例生成 → 测试执行 → 报告生成 → 文档生成

架构:
- 使用 TypedDict 定义 Agent 状态 (AgentState)
- 每个流水线阶段是一个 LangGraph 节点
- 条件边控制流程分支（是否通过 / 是否使用 LLM / 是否有 API 端点）
"""

from __future__ import annotations

import json
import uuid
import re
import os
from typing import TypedDict, Annotated, Optional
from datetime import datetime, timezone, timedelta
from operator import add

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate

from app.services.llm_service import create_chat_model, get_model_name
from app.services.code_analyzer import (
    analyze_source_code,
    save_source_code,
    _extract_functions_python,
    _extract_classes_python,
    _extract_api_endpoints,
    _extract_imports_python,
)
from app.services.test_case_generator import (
    generate_test_cases_from_analysis,
    generate_test_cases_with_llm,
    to_test_case,
)
from app.models.schemas import (
    CodeAnalysisResult,
    GeneratedTestCase,
    TestCase,
    TestCaseType,
    TestStatus,
    TestRun,
    Report,
    PipelineStage,
)


# ======================== Agent 状态定义 ========================

class AgentState(TypedDict):
    """LangGraph Agent 的全局状态"""
    # 输入
    source_code: str                          # 源码内容
    filename: str                              # 文件名
    file_id: str                               # 文件 ID
    filepath: str                              # 文件保存路径

    # 分析结果
    analysis: Optional[dict]                   # 代码分析结果 (dict形式)
    llm_analysis: Optional[dict]               # LLM 深度分析结果
    thinking: str                              # Agent 思考过程

    # 测试用例
    test_cases: list[dict]                     # 生成的测试用例 (dict列表)
    test_case_count: int                       # 用例数量
    rule_case_count: int                       # 规则生成数量
    llm_case_count: int                        # LLM 生成数量

    # 测试执行
    test_run_id: str                           # 测试运行 ID
    test_results: Optional[dict]               # 测试结果
    pass_rate: float                           # 通过率
    total_tests: int                           # 总用例数
    passed_tests: int                          # 通过数
    failed_tests: int                          # 失败数

    # 报告
    report_id: str                             # 报告 ID
    ready_for_approval: bool                   # 是否可审批

    # 流程控制
    current_stage: str                         # 当前阶段
    messages: list[dict]                       # Agent 消息日志
    errors: list[str]                          # 错误收集


# ======================== LangGraph 节点实现 ========================

# ─── 阶段 1: 源码保存 ───

def node_save_source(state: AgentState) -> AgentState:
    """LangGraph 节点：保存上传的源码文件"""
    file_id = state.get("file_id") or str(uuid.uuid4())
    source_info = save_source_code(file_id, state["source_code"], state["filename"])

    state["file_id"] = file_id
    state["filepath"] = source_info.filepath
    state["current_stage"] = PipelineStage.AUDIT.value
    state["messages"].append({
        "stage": "upload",
        "action": f"源码文件《{state['filename']}》已保存 ({len(state['source_code'])} 字符)",
    })
    return state


# ─── 阶段 2: 代码静态分析 ───

def node_analyze_code(state: AgentState) -> AgentState:
    """LangGraph 节点：对源码进行静态分析（正则提取）"""
    analysis_result = analyze_source_code(state["source_code"], state["filename"])
    state["analysis"] = analysis_result.model_dump(mode="json")
    state["current_stage"] = PipelineStage.AUDIT.value

    lang = state["analysis"].get("language", "unknown")
    funcs = len(state["analysis"].get("functions") or [])
    classes = len(state["analysis"].get("classes") or [])
    apis = len(state["analysis"].get("api_endpoints") or [])
    state["messages"].append({
        "stage": "analyze",
        "action": f"静态分析完成: {lang}, {funcs}个函数, {classes}个类, {apis}个API端点",
    })
    return state


# ─── 阶段 3: LLM 深度分析 ───

async def node_llm_analysis(state: AgentState) -> AgentState:
    """LangGraph 节点：使用 LangChain LLM 对源码进行深度分析"""
    model = create_chat_model(temperature=0.3)
    source_code = state["source_code"]
    filename = state["filename"]

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一个资深软件架构师和测试专家，擅长分析代码结构、提取功能需求和发现潜在问题。请用中文回答。"),
        ("human", """请分析以下源代码文件，提取关键信息并给出结构化分析：

文件名: {filename}
代码行数: {line_count}

代码内容:
```
{source_code}
```

请分析并给出以下内容（用JSON格式）：
{{
  "software_position": "软件定位（一句话描述）",
  "core_functions": ["核心功能1", "核心功能2"],
  "key_modules": ["关键模块1", "关键模块2"],
  "user_requirements": ["用户需求1", "用户需求2"],
  "potential_bugs": ["潜在问题1"],
  "test_suggestions": ["建议测试点1", "建议测试点2"]
}}

只输出JSON，不要任何其他解释。"""),
    ])

    try:
        chain = prompt | model
        response = chain.invoke({
            "filename": filename,
            "line_count": state["source_code"].count('\n') + 1,
            "source_code": source_code[:3000],
        })

        content = response.content.strip() if hasattr(response, 'content') else str(response)
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            state["llm_analysis"] = json.loads(json_match.group())
            state["messages"].append({
                "stage": "llm_analyze",
                "action": f"LLM深度分析完成: {state['llm_analysis'].get('software_position', 'N/A')}",
            })
        else:
            raise ValueError("无法从LLM响应中提取JSON")
    except Exception as e:
        state["llm_analysis"] = {
            "software_position": "LLM分析降级",
            "core_functions": [],
            "key_modules": [],
            "user_requirements": [],
            "potential_bugs": [],
            "test_suggestions": [],
        }
        state["errors"].append(f"LLM分析失败: {e}")

    state["current_stage"] = PipelineStage.AUDIT.value
    return state


# ─── 阶段 4: 智能生成测试用例 ───

async def node_generate_tests(state: AgentState) -> AgentState:
    """LangGraph 节点：基于分析结果智能生成测试用例（规则 + LLM 双轨）"""
    analysis = CodeAnalysisResult(**state["analysis"]) if state.get("analysis") else None
    if not analysis:
        state["test_cases"] = []
        state["test_case_count"] = 0
        return state

    # 规则引擎生成
    rule_cases = generate_test_cases_from_analysis(analysis, state.get("filepath", ""))
    rule_count = len(rule_cases)

    # LangChain LLM 智能生成
    llm_cases = []
    try:
        llm_result = await generate_test_cases_with_llm(
            state["source_code"],
            state["filename"],
            analysis,
        )
        llm_cases = llm_result.get("cases", [])
        state["thinking"] = llm_result.get("thinking", "")
    except Exception as e:
        state["errors"].append(f"LLM测试生成失败: {e}")
        state["thinking"] = f"LLM测试生成异常: {e}"

    # 合并所有用例
    all_cases = rule_cases + llm_cases
    state["test_cases"] = [c.model_dump(mode="json") for c in all_cases]
    state["test_case_count"] = len(all_cases)
    state["rule_case_count"] = rule_count
    state["llm_case_count"] = len(llm_cases)

    state["messages"].append({
        "stage": "generate_tests",
        "action": f"测试用例生成完成: 总计{len(all_cases)}条 (规则{rule_count} + LLM{len(llm_cases)})",
    })
    state["current_stage"] = PipelineStage.TESTING.value
    return state


# ─── 阶段 5: 执行测试 ───

async def node_execute_tests(state: AgentState) -> AgentState:
    """LangGraph 节点：执行生成的测试用例"""
    from app.services.test_runner import run_all_tests

    if not state.get("test_cases"):
        return state

    # 转换为 TestCase 对象
    test_case_objects = []
    for tc_dict in state["test_cases"]:
        try:
            tc = GeneratedTestCase(**tc_dict)
            test_case_objects.append(to_test_case(tc))
        except Exception:
            continue

    if not test_case_objects:
        return state

    # 执行测试
    try:
        test_run = await run_all_tests(
            base_url="http://localhost:8000",
            test_cases=test_case_objects,
        )

        state["test_run_id"] = test_run.id
        state["pass_rate"] = test_run.pass_rate
        state["total_tests"] = test_run.total
        state["passed_tests"] = test_run.passed
        state["failed_tests"] = test_run.failed

        state["messages"].append({
            "stage": "execute_tests",
            "action": f"测试执行完成: {test_run.passed}/{test_run.total} 通过, 通过率 {test_run.pass_rate}%",
        })
    except Exception as e:
        state["errors"].append(f"测试执行失败: {e}")

    state["current_stage"] = PipelineStage.REPORTING.value
    return state


# ─── 阶段 6: 生成测试报告 ───

def node_generate_report(state: AgentState) -> AgentState:
    """LangGraph 节点：使用 LangChain LLM 生成测试验收报告"""
    from app.services.report_generator import REPORTS_DIR

    model = create_chat_model(temperature=0.3)
    tz = timezone(timedelta(hours=8))
    duration = 0.0

    is_100 = state.get("pass_rate", 0) == 100.0

    if is_100:
        report_prompt = ChatPromptTemplate.from_messages([
            ("system", "你是一个资深 QA 经理，请用中文做出专业的测试验收总结。"),
            ("human", """测试全部通过（通过率100%）！

测试统计：总用例 {total}，全部通过。
请给出3条简洁的验收通过建议，格式为每行一条"- "开头的要点。用中文。"""),
        ])
    else:
        report_prompt = ChatPromptTemplate.from_messages([
            ("system", "你是一个资深 QA 经理，请用中文给出专业的修复建议。"),
            ("human", """测试未全部通过。

测试概览：总数 {total}，通过 {passed}，失败 {failed}，通过率 {pass_rate}%

请根据以上测试结果，给出3-5条具体的修复建议，每条以"- "开头，用中文。"""),
        ])

    try:
        chain = report_prompt | model
        response = chain.invoke({
            "total": state.get("total_tests", 0),
            "passed": state.get("passed_tests", 0),
            "failed": state.get("failed_tests", 0),
            "pass_rate": state.get("pass_rate", 0),
        })
        result_text = response.content if hasattr(response, 'content') else str(response)
        recommendations = [
            line.strip() for line in result_text.split("\n")
            if line.strip().startswith("-")
        ]
        if not recommendations:
            recommendations = [result_text]
    except Exception as e:
        state["errors"].append(f"报告生成失败: {e}")
        recommendations = [
            f"- 测试完成，通过率 {state.get('pass_rate', 0)}%",
            "- 请查看详细测试结果",
        ]

    # 构建报告
    report_id = str(uuid.uuid4())
    now = datetime.now(tz)
    report_data = {
        "id": report_id,
        "summary": {
            "run_id": state.get("test_run_id", ""),
            "run_name": f"LangGraph-QA-Agent-{now.strftime('%Y%m%d-%H%M%S')}",
            "total_tests": state.get("total_tests", 0),
            "passed": state.get("passed_tests", 0),
            "failed": state.get("failed_tests", 0),
            "errors": 0,
            "pass_rate": state.get("pass_rate", 0),
            "duration_seconds": round(duration, 2),
            "generated_at": now.isoformat(),
        },
        "error_details": [],
        "recommendations": recommendations,
        "is_100_percent_pass": is_100,
        "ready_for_approval": is_100,
    }

    # 持久化
    os.makedirs(REPORTS_DIR, exist_ok=True)
    report_path = os.path.join(REPORTS_DIR, f"{report_id}.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)

    state["report_id"] = report_id
    state["ready_for_approval"] = is_100
    state["messages"].append({
        "stage": "generate_report",
        "action": f"测试报告生成完成: id={report_id}, 可审批={is_100}",
    })
    state["current_stage"] = PipelineStage.APPROVAL.value if is_100 else PipelineStage.REPORTING.value
    return state


# ─── 阶段 7: 完成 ───

def node_finish(state: AgentState) -> AgentState:
    """LangGraph 节点：流水线完成"""
    state["current_stage"] = PipelineStage.COMPLETED.value
    state["messages"].append({
        "stage": "finish",
        "action": f"QA Agent 流水线完成! 通过率 {state.get('pass_rate', 0)}%, 报告ID {state.get('report_id', 'N/A')}",
    })
    return state


# ======================== 条件路由 ========================

def should_continue(state: AgentState) -> str:
    """条件边：决定流水线是否继续"""
    if state.get("errors") and len(state["errors"]) > 3:
        return "finish"
    return "continue"


# ======================== 构建 LangGraph Agent ========================

def create_qa_agent() -> StateGraph:
    """创建 QA Agent 的 LangGraph 流水线

    返回:
        StateGraph: 编译好的 LangGraph Agent，可以直接 .ainvoke() 调用
    """
    # 创建状态图
    workflow = StateGraph(AgentState)

    # 添加节点
    workflow.add_node("save_source", node_save_source)
    workflow.add_node("analyze_code", node_analyze_code)
    workflow.add_node("llm_analysis", node_llm_analysis)
    workflow.add_node("generate_tests", node_generate_tests)
    workflow.add_node("execute_tests", node_execute_tests)
    workflow.add_node("generate_report", node_generate_report)
    workflow.add_node("finish", node_finish)

    # 设置入口
    workflow.set_entry_point("save_source")

    # 添加边
    workflow.add_edge("save_source", "analyze_code")
    workflow.add_edge("analyze_code", "llm_analysis")
    workflow.add_edge("llm_analysis", "generate_tests")
    workflow.add_edge("generate_tests", "execute_tests")
    workflow.add_edge("execute_tests", "generate_report")
    workflow.add_edge("generate_report", "finish")

    # 编译
    return workflow.compile()


# ======================== 便捷调用接口 ========================

async def run_qa_pipeline(
    source_code: str,
    filename: str,
    file_id: str | None = None,
) -> AgentState:
    """一键运行 QA Agent 完整流水线

    Args:
        source_code: 上传的源码内容
        filename: 文件名
        file_id: 可选的预生成文件ID

    Returns:
        AgentState: 包含完整流水线结果的 Agent 状态
    """
    agent = create_qa_agent()

    initial_state: AgentState = {
        "source_code": source_code,
        "filename": filename,
        "file_id": file_id or str(uuid.uuid4()),
        "filepath": "",
        "analysis": None,
        "llm_analysis": None,
        "thinking": "",
        "test_cases": [],
        "test_case_count": 0,
        "rule_case_count": 0,
        "llm_case_count": 0,
        "test_run_id": "",
        "test_results": None,
        "pass_rate": 0.0,
        "total_tests": 0,
        "passed_tests": 0,
        "failed_tests": 0,
        "report_id": "",
        "ready_for_approval": False,
        "current_stage": "idle",
        "messages": [],
        "errors": [],
    }

    result = await agent.ainvoke(initial_state)
    return result


async def run_qa_pipeline_analysis_only(
    source_code: str,
    filename: str,
) -> dict:
    """仅运行流水线的分析阶段（上传 + 静态分析 + LLM分析）

    Returns:
        dict: 包含分析结果和 source 信息
    """
    file_id = str(uuid.uuid4())

    # 手动执行前三个节点
    agent = create_qa_agent()

    initial_state: AgentState = {
        "source_code": source_code,
        "filename": filename,
        "file_id": file_id,
        "filepath": "",
        "analysis": None,
        "llm_analysis": None,
        "thinking": "",
        "test_cases": [],
        "test_case_count": 0,
        "rule_case_count": 0,
        "llm_case_count": 0,
        "test_run_id": "",
        "test_results": None,
        "pass_rate": 0.0,
        "total_tests": 0,
        "passed_tests": 0,
        "failed_tests": 0,
        "report_id": "",
        "ready_for_approval": False,
        "current_stage": "idle",
        "messages": [],
        "errors": [],
    }

    state = node_save_source(initial_state)
    state = node_analyze_code(state)
    state = await node_llm_analysis(state)

    return {
        "source": {
            "id": state["file_id"],
            "filename": state["filename"],
            "filepath": state["filepath"],
            "language": state["analysis"].get("language", "unknown"),
            "size": len(state["source_code"]),
        },
        "analysis": state["analysis"],
        "llm_analysis": state["llm_analysis"],
    }
