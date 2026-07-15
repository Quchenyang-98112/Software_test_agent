"""文档生成服务 — 基于 LangChain + ChatPromptTemplate 自动生成各类文档"""
import uuid
import json
import os
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
load_dotenv()

from langchain_core.prompts import ChatPromptTemplate

from app.models.schemas import Document, DocType, PipelineStage
from app.services.test_runner import set_current_stage
from app.services.llm_service import create_chat_model

DOCS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "docs")
os.makedirs(DOCS_DIR, exist_ok=True)


async def generate_document(doc_type: DocType, version: str = "1.0.0", source_analysis: dict | None = None) -> Document:
    """使用 LangChain LLM 根据文档类型生成对应的文档"""
    set_current_stage(PipelineStage.DOCUMENTATION)

    tz = timezone(timedelta(hours=8))
    doc_id = str(uuid.uuid4())

    if doc_type == DocType.DEV_MANUAL:
        title, content = await _build_dev_manual(version, source_analysis)
    elif doc_type == DocType.USER_GUIDE:
        title, content = await _build_user_guide(version, source_analysis)
    elif doc_type == DocType.TEST_REPORT:
        title, content = await _build_test_report(version, source_analysis)
    else:
        title, content = "未知文档", "未支持的文档类型"

    doc = Document(
        id=doc_id,
        doc_type=doc_type,
        title=title,
        version=version,
        content=content,
        generated_at=datetime.now(tz),
    )

    # 持久化
    doc_path = os.path.join(DOCS_DIR, f"{doc_id}.json")
    with open(doc_path, "w", encoding="utf-8") as f:
        json.dump(doc.model_dump(mode="json"), f, ensure_ascii=False, indent=2)

    set_current_stage(PipelineStage.COMPLETED)
    return doc


async def _build_dev_manual(version: str, source_analysis: dict | None = None) -> tuple[str, str]:
    """使用 LangChain ChatPromptTemplate 生成开发手册"""
    title = "开发手册"
    source_info = ""
    if source_analysis:
        source_info = f"""
基于源码分析结果：
- 软件定位: {source_analysis.get('software_position', '未分析')}
- 核心功能: {', '.join(source_analysis.get('core_functions', []))}
- 关键模块: {', '.join(source_analysis.get('key_modules', []))}
- 潜在问题: {', '.join(source_analysis.get('potential_bugs', []))}
"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一个资深技术文档工程师，擅长编写开发手册。"),
        ("human", """请为"自动化测试与发布验收系统(Agent Quality)"生成一份专业的《开发手册》(v{version})，使用 Markdown 格式。
{source_info}
要求包含以下章节：
1. 项目概述（一句话说清楚系统定位和核心价值）
2. 技术栈（后端 Python FastAPI, 前端 React + TypeScript + Vite, AI 框架 LangChain + LangGraph, LLM DeepSeek-v4-flash）
3. 项目结构（backend/app/api/, models/, services/, data/; frontend/src/pages/, components/, services/）
4. 核心模块说明（agent_pipeline, test_runner, report_generator, doc_generator, llm_service, code_analyzer, test_case_generator）
5. LangGraph Agent 工作流（源码保存 → 静态分析 → LLM深度分析 → 智能用例生成 → 测试执行 → 报告生成 → 文档输出）
6. 环境变量（TEST_BASE_URL, OPENAI_API_KEY, OPENAI_BASE_URL, LLM_MODEL）
7. 本地开发指南

请用中文，专业简洁，每个章节内容充实但不冗长，约500-800字。"""),
    ])

    try:
        model = create_chat_model(temperature=0.3)
        chain = prompt | model
        response = chain.invoke({"version": version, "source_info": source_info})
        content = response.content if hasattr(response, 'content') else str(response)
        content = f"# {title} (v{version})\n\n> 本文档由 LangChain + DeepSeek-v4-flash AI 自动生成\n\n{content}"
    except Exception as e:
        content = f"# {title} (v{version})\n\n> 文档生成失败: {e}\n\n请联系管理员检查 AI 服务配置。"
    return title, content


async def _build_user_guide(version: str, source_analysis: dict | None = None) -> tuple[str, str]:
    """使用 LangChain ChatPromptTemplate 生成用户使用说明"""
    title = "用户使用说明"
    source_info = ""
    if source_analysis:
        source_info = f"""
基于源码分析结果：
- 软件定位: {source_analysis.get('software_position', '未分析')}
- 核心功能: {', '.join(source_analysis.get('core_functions', []))}
- 用户需求: {', '.join(source_analysis.get('user_requirements', []))}
"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一个用户体验文档工程师，擅长编写用户手册。"),
        ("human", """请为"自动化测试与发布验收系统(Agent Quality)"生成一份专业的《用户使用说明》(v{version})，使用 Markdown 格式。
{source_info}
要求包含以下章节：
1. 系统简介（面向用户的简要介绍——这是一个基于LangChain的AI软件测试Agent，能够自动分析源码、生成测试用例、执行测试、生成报告）
2. 操作流程（上传源码 → 智能分析 → 生成用例 → 执行测试 → 查看报告 → 迭代修复，每步详细说明）
3. 页面导航（仪表盘/测试报告/审批上线/文档中心 四个页面的功能说明）
4. LangGraph Agent 能力说明（源码分析、单元测试、边界测试、集成测试、报告生成）
5. 状态说明（pending/running/passed/failed/error 五种状态的含义）
6. 常见问题（至少3个FAQ）

请用中文，面向非技术用户，清晰易懂，约500-800字。"""),
    ])

    try:
        model = create_chat_model(temperature=0.3)
        chain = prompt | model
        response = chain.invoke({"version": version, "source_info": source_info})
        content = response.content if hasattr(response, 'content') else str(response)
        content = f"# {title} (v{version})\n\n> 本文档由 LangChain + DeepSeek-v4-flash AI 自动生成\n\n{content}"
    except Exception as e:
        content = f"# {title} (v{version})\n\n> 文档生成失败: {e}\n\n请联系管理员检查 AI 服务配置。"
    return title, content


async def _build_test_report(version: str, source_analysis: dict | None = None) -> tuple[str, str]:
    """使用 LangChain ChatPromptTemplate 生成测试报告文档"""
    title = "AI测试报告"
    source_info = ""
    if source_analysis:
        source_info = f"""
基于源码分析：
- 软件定位: {source_analysis.get('software_position', '未分析')}
- 核心功能: {', '.join(source_analysis.get('core_functions', []))}
- 测试建议: {', '.join(source_analysis.get('test_suggestions', []))}
- 潜在问题: {', '.join(source_analysis.get('potential_bugs', []))}
"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一个资深软件测试经理，擅长编写测试报告。"),
        ("human", """请生成一份专业的AI测试报告(v{version})，使用 Markdown 格式。
{source_info}
要求包含以下章节：
1. 测试概述（测试目标、范围、策略）
2. 源码分析结果（软件定位、核心功能、关键模块）
3. 测试用例设计（单元测试、边界测试、集成测试、安全测试）
4. 执行结果统计（通过/失败/异常分布）
5. 缺陷分析（按严重程度分类）
6. 改进建议（给开发人员的反馈）
7. 测试结论（是否满足发布标准）

请用中文，专业严谨，约600-1000字。"""),
    ])

    try:
        model = create_chat_model(temperature=0.3)
        chain = prompt | model
        response = chain.invoke({"version": version, "source_info": source_info})
        content = response.content if hasattr(response, 'content') else str(response)
        content = f"# {title} (v{version})\n\n> 本文档由 LangChain + DeepSeek-v4-flash AI 自动生成\n\n{content}"
    except Exception as e:
        content = f"# {title} (v{version})\n\n> 文档生成失败: {e}\n\n请联系管理员检查 AI 服务配置。"
    return title, content


def load_document(doc_id: str) -> Document | None:
    """加载单篇文档"""
    doc_path = os.path.join(DOCS_DIR, f"{doc_id}.json")
    if not os.path.exists(doc_path):
        return None
    with open(doc_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return Document(**data)


def list_documents() -> list[Document]:
    """列出所有文档"""
    docs = []
    if not os.path.exists(DOCS_DIR):
        return docs
    for filename in os.listdir(DOCS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(DOCS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                docs.append(Document(**data))
            except (json.JSONDecodeError, Exception) as e:
                print(f"[list_documents] 跳过损坏的文档文件 {filename}: {e}")
                continue
    docs.sort(key=lambda d: d.generated_at, reverse=True)
    return docs
