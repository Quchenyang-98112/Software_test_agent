"""缺陷管理服务"""
from __future__ import annotations

import os
import json
import uuid
from datetime import datetime, timezone, timedelta

from app.models.schemas import (
    TestDefect, DefectReport, DefectSeverity, TestPhase,
    TestExecutionRun, TestExecutionResult, TestStatus,
)
from app.services.llm_service import chat_async

DEFECTS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "defects")
os.makedirs(DEFECTS_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_defect_report(report: DefectReport):
    """保存缺陷报告"""
    filepath = os.path.join(DEFECTS_DIR, f"{report.id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, ensure_ascii=False, indent=2)


def get_defect_report(report_id: str) -> DefectReport | None:
    """获取缺陷报告"""
    filepath = os.path.join(DEFECTS_DIR, f"{report_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return DefectReport(**data)


def list_defect_reports() -> list[DefectReport]:
    """列出所有缺陷报告"""
    reports = []
    if not os.path.exists(DEFECTS_DIR):
        return reports
    for filename in os.listdir(DEFECTS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(DEFECTS_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            reports.append(DefectReport(**data))
    reports.sort(key=lambda r: r.generated_at, reverse=True)
    return reports


def delete_defect_report(report_id: str) -> bool:
    """删除缺陷报告"""
    filepath = os.path.join(DEFECTS_DIR, f"{report_id}.json")
    if not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


def extract_defects_from_results(execution_run: TestExecutionRun) -> list[TestDefect]:
    """从执行结果中提取缺陷"""
    defects = []
    for result in execution_run.results:
        if result.status in [TestStatus.FAILED, TestStatus.ERROR]:
            # 推断严重程度
            if result.status == TestStatus.ERROR:
                severity = DefectSeverity.CRITICAL
            elif result.test_phase == TestPhase.UNIT:
                severity = DefectSeverity.MAJOR
            elif result.test_phase == TestPhase.ACCEPTANCE:
                severity = DefectSeverity.CRITICAL
            else:
                severity = DefectSeverity.MINOR
            
            defect = TestDefect(
                id=str(uuid.uuid4()),
                case_id=result.case_id,
                case_number=result.case_number,
                case_title=result.case_title,
                test_phase=result.test_phase,
                severity=severity,
                description=f"用例 [{result.case_number}] {result.case_title} 执行{result.status.value}",
                actual_result=result.actual_response or result.error_message or "无响应",
                expected_result=f"期望状态: PASSED, 实际状态: {result.status.value}",
                steps_to_reproduce=f"执行阶段: {result.test_phase.value}, 用例编号: {result.case_number}",
            )
            defects.append(defect)
    
    return defects


async def generate_defect_report(
    execution_run: TestExecutionRun,
    source_file_ids: list[str] = [],
) -> DefectReport:
    """生成缺陷报告"""
    defects = extract_defects_from_results(execution_run)
    
    critical = sum(1 for d in defects if d.severity == DefectSeverity.CRITICAL)
    major = sum(1 for d in defects if d.severity == DefectSeverity.MAJOR)
    minor = sum(1 for d in defects if d.severity == DefectSeverity.MINOR)
    trivial = sum(1 for d in defects if d.severity == DefectSeverity.TRIVIAL)
    
    # 用 LLM 生成报告正文
    defects_text = "\n".join([
        f"- [{d.severity.value}] {d.case_number} {d.case_title}: {d.description}"
        for d in defects[:50]
    ])
    
    system_prompt = "你是一位资深QA工程师，请用中文撰写专业的缺陷分析报告。"
    prompt = f"""根据以下测试执行结果，生成一份测试缺陷报告：

## 执行概况
- 总用例数: {execution_run.total}
- 通过: {execution_run.passed}
- 失败: {execution_run.failed}
- 错误: {execution_run.error}
- 通过率: {execution_run.pass_rate}%

## 缺陷列表
{defects_text if defects_text else "所有用例均通过，无缺陷"}

## 缺陷分类统计
- 致命: {critical} 个
- 严重: {major} 个
- 一般: {minor} 个
- 轻微: {trivial} 个

请按以下格式输出缺陷报告（Markdown）：

# 测试缺陷报告

## 1. 缺陷概览
（一句话总体概述）

## 2. 缺陷统计分析
（按严重程度分类统计，附占比）

## 3. 缺陷详情
（每条缺陷详细描述，含复现步骤和建议）

## 4. 风险评估
（整体质量风险评估）

## 5. 修复建议
（分优先级的修复建议，供开发Agent参考）"""

    try:
        content = await chat_async(prompt=prompt, system_prompt=system_prompt, temperature=0.3, max_tokens=4096)
    except Exception:
        content = f"# 测试缺陷报告\n\n共发现 {len(defects)} 个缺陷\n\n" + defects_text
    
    report = DefectReport(
        id=str(uuid.uuid4()),
        execution_run_id=execution_run.id,
        title=f"测试缺陷报告-{datetime.now(_get_tz()).strftime('%Y%m%d-%H%M%S')}",
        summary=f"共发现{len(defects)}个缺陷（致命{critical}、严重{major}、一般{minor}、轻微{trivial}）",
        total_defects=len(defects),
        critical_count=critical,
        major_count=major,
        minor_count=minor,
        trivial_count=trivial,
        defects=defects,
        content=content,
        generated_at=datetime.now(_get_tz()),
    )
    
    save_defect_report(report)
    return report
