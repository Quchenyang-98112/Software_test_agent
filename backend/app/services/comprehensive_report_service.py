"""综合测试报告服务 — 汇总全流程所有产出物"""
from __future__ import annotations

import os
import json
import uuid
from datetime import datetime, timezone, timedelta

from app.models.schemas import ComprehensiveReport
from app.services.llm_service import chat_async, chat_async_stream

REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "comprehensive_reports")
os.makedirs(REPORTS_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_report(report: ComprehensiveReport):
    """持久化报告"""
    filepath = os.path.join(REPORTS_DIR, f"{report.id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, ensure_ascii=False, indent=2)


def get_report(report_id: str) -> ComprehensiveReport | None:
    """获取报告"""
    filepath = os.path.join(REPORTS_DIR, f"{report_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ComprehensiveReport(**data)


def list_reports() -> list[ComprehensiveReport]:
    """列出所有报告"""
    reports = []
    if not os.path.exists(REPORTS_DIR):
        return reports
    for filename in os.listdir(REPORTS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(REPORTS_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            reports.append(ComprehensiveReport(**data))
    reports.sort(key=lambda r: r.generated_at, reverse=True)
    return reports


def delete_report(report_id: str) -> bool:
    """删除报告"""
    filepath = os.path.join(REPORTS_DIR, f"{report_id}.json")
    if not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


def _format_download_content(report: ComprehensiveReport) -> str:
    """格式化报告下载内容"""
    return f"""# {report.title}

**版本**: {report.version}
**生成时间**: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}

---

{report.content}

---

## 报告元数据
- 关联需求文档: {', '.join(report.requirement_ids) if report.requirement_ids else '无'}
- 关联源码文件: {', '.join(report.source_file_ids) if report.source_file_ids else '无'}
- 测试计划ID: {report.test_plan_id or '无'}
- 用例设计ID: {', '.join(report.test_case_design_ids) if report.test_case_design_ids else '无'}
- 执行运行ID: {', '.join(report.execution_run_ids) if report.execution_run_ids else '无'}
- 缺陷报告ID: {report.defect_report_id or '无'}
"""


def get_download_content(report_id: str) -> str | None:
    """获取报告下载文本内容"""
    report = get_report(report_id)
    if not report:
        return None
    return _format_download_content(report)


async def generate_comprehensive_report(
    requirement_texts: list[str] = [],
    source_summaries: list[str] = [],
    test_plan_text: str = "",
    test_case_summary: str = "",
    execution_summary: str = "",
    defect_summary: str = "",
) -> ComprehensiveReport:
    """生成综合测试报告"""
    
    req_text = "\n\n".join(requirement_texts)
    src_text = "\n\n".join(source_summaries)
    
    system_prompt = "你是一位资深的QA测试经理，请用中文撰写专业的综合测试报告。"
    
    prompt = f"""请根据以下所有测试产物的信息，编写一份完整的综合测试报告：

## 1. 需求文档
{req_text[:2000] if req_text else "（未提供）"}

## 2. 源码概览
{src_text[:2000] if src_text else "（未提供）"}

## 3. 测试计划
{test_plan_text[:2000] if test_plan_text else "（未提供）"}

## 4. 用例设计
{test_case_summary[:1500] if test_case_summary else "（未提供）"}

## 5. 测试执行
{execution_summary[:1500] if execution_summary else "（未提供）"}

## 6. 缺陷报告
{defect_summary[:1500] if defect_summary else "（未提供）"}

请按以下结构输出综合测试报告（Markdown格式）：

# 综合测试报告

## 1. 引言
（测试背景、目的、范围概述）

## 2. 测试对象
（被测软件/系统简介）

## 3. 测试策略与方法
（采用的测试策略、方法、阶段划分）

## 4. 测试用例设计概览
（用例总数、各阶段分布、优先级分布）

## 5. 测试执行结果
（各阶段执行情况、通过率、关键指标）

## 6. 缺陷分析
（缺陷分类、严重程度分布、趋势分析）

## 7. 质量评估
（整体质量评价、风险点、遗留问题）

## 8. 改进建议
（过程改进建议、后续测试建议）

## 9. 结论
（是否建议上线/发布）"""

    content = await chat_async(prompt=prompt, system_prompt=system_prompt, temperature=0.3, max_tokens=8192)
    
    report = ComprehensiveReport(
        id=str(uuid.uuid4()),
        title=f"QA综合测试报告-{datetime.now(_get_tz()).strftime('%Y%m%d-%H%M%S')}",
        content=content,
        summary=f"综合测试报告，覆盖需求分析、用例设计、测试执行、缺陷管理全流程",
        generated_at=datetime.now(_get_tz()),
    )
    
    save_report(report)
    return report
