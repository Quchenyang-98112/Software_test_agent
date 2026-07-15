"""报告生成服务 — 基于 LangChain + ChatPromptTemplate 生成《测试结果分析与验收报告》"""
import uuid
import json
import os
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
load_dotenv()

from langchain_core.prompts import ChatPromptTemplate

from app.models.schemas import (
    Report,
    ReportSummary,
    ErrorDetail,
    TestRun,
    TestStatus,
    PipelineStage,
)
from app.services.test_runner import set_current_stage
from app.services.llm_service import chat, create_chat_model

REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "reports")
os.makedirs(REPORTS_DIR, exist_ok=True)


def _generate_ai_recommendations(test_run: TestRun) -> list[str]:
    """使用 LangChain + DeepSeek-v4-flash 生成分析修复建议"""
    is_100 = test_run.pass_rate == 100.0
    model = create_chat_model(temperature=0.3)

    if is_100:
        prompt = ChatPromptTemplate.from_messages([
            ("system", "你是一个资深 QA 经理，请用中文做出专业的测试验收总结。"),
            ("human", "测试全部通过（通过率100%），请给出3条简洁的验收通过建议，格式为每行一条\"- \"开头的要点。用中文。"),
        ])
    else:
        errors_text = "\n".join([
            f"- [{log['test_case_id']}] {log['test_case_name']}: {log.get('error_message', '未知')}"
            for log in test_run.error_logs
        ])
        prompt = ChatPromptTemplate.from_messages([
            ("system", "你是一个资深 QA 经理，请用中文给出专业的修复建议。"),
            ("human", """以下测试未通过，请给出3-5条具体的修复建议：

测试概览：总数 {total}，通过 {passed}，失败 {failed}，异常 {error}，通过率 {pass_rate}%

错误详情：
{error_logs}

请给出精炼的修复建议，每条以"- "开头，用中文。"""),
        ])

    try:
        chain = prompt | model
        if is_100:
            response = chain.invoke({})
        else:
            response = chain.invoke({
                "total": test_run.total,
                "passed": test_run.passed,
                "failed": test_run.failed,
                "error": test_run.error,
                "pass_rate": test_run.pass_rate,
                "error_logs": errors_text,
            })
        result_text = response.content if hasattr(response, 'content') else str(response)
        lines = [line.strip() for line in result_text.split("\n") if line.strip().startswith("-")]
        return lines if lines else [result_text]
    except Exception:
        pass

    # Fallback: 备用规则
    if is_100:
        return [
            "- 所有测试用例全部通过，代码质量达标",
            "- 建议立即提交审批，进入上线流程",
            "- 接口响应时间、状态码、返回内容均符合预期",
        ]
    else:
        recs = []
        if test_run.failed > 0:
            recs.append(f"- 存在 {test_run.failed} 个失败用例，需修复后重新测试")
        if test_run.error > 0:
            recs.append(f"- 出现 {test_run.error} 个执行错误，请排查网络/服务状态")
        recs.append(f"- LangChain AI 分析暂时不可用，备用规则已生效")
        return recs


def generate_report(test_run: TestRun) -> Report:
    """根据 TestRun 生成验收报告（LangChain AI 分析建议）"""
    set_current_stage(PipelineStage.REPORTING)

    tz = timezone(timedelta(hours=8))
    duration = 0.0
    if test_run.started_at and test_run.finished_at:
        duration = (test_run.finished_at - test_run.started_at).total_seconds()

    summary = ReportSummary(
        run_id=test_run.id,
        run_name=test_run.name,
        total_tests=test_run.total,
        passed=test_run.passed,
        failed=test_run.failed,
        errors=test_run.error,
        pass_rate=test_run.pass_rate,
        duration_seconds=round(duration, 2),
        generated_at=datetime.now(tz),
    )

    error_details: list[ErrorDetail] = []
    for log in test_run.error_logs:
        error_details.append(
            ErrorDetail(
                test_case_id=log["test_case_id"],
                test_case_name=log["test_case_name"],
                error_type="FAILED" if log["status"] == "failed" else "ERROR",
                error_message=log.get("error_message", "未知错误"),
                stack_trace=log.get("error_trace"),
            )
        )

    is_100 = test_run.pass_rate == 100.0
    recommendations = _generate_ai_recommendations(test_run)

    report = Report(
        id=str(uuid.uuid4()),
        summary=summary,
        error_details=error_details,
        recommendations=recommendations,
        is_100_percent_pass=is_100,
        ready_for_approval=is_100,
    )

    # 持久化到文件
    report_path = os.path.join(REPORTS_DIR, f"{report.id}.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, ensure_ascii=False, indent=2)

    set_current_stage(PipelineStage.APPROVAL)
    return report


def load_report(report_id: str) -> Report | None:
    """从文件加载报告"""
    report_path = os.path.join(REPORTS_DIR, f"{report_id}.json")
    if not os.path.exists(report_path):
        return None
    with open(report_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return Report(**data)


def list_reports() -> list[Report]:
    """列出所有报告"""
    reports = []
    if not os.path.exists(REPORTS_DIR):
        return reports
    for filename in os.listdir(REPORTS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(REPORTS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                reports.append(Report(**data))
            except (json.JSONDecodeError, Exception) as e:
                print(f"[list_reports] 跳过损坏的报告文件 {filename}: {e}")
                continue
    reports.sort(key=lambda r: r.summary.generated_at, reverse=True)
    return reports


def rename_report(report_id: str, new_name: str) -> Report | None:
    """重命名报告（修改 run_name）"""
    report = load_report(report_id)
    if not report:
        return None
    report.summary.run_name = new_name
    report_path = os.path.join(REPORTS_DIR, f"{report_id}.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    return report


def delete_report(report_id: str) -> bool:
    """删除报告"""
    report_path = os.path.join(REPORTS_DIR, f"{report_id}.json")
    if os.path.exists(report_path):
        os.remove(report_path)
        return True
    return False
