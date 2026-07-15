"""综合测试报告 API"""
from __future__ import annotations

import json
import io
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse
from app.services import comprehensive_report_service, requirement_service
from app.services.code_analyzer import list_source_files, get_source_code_by_id
from app.services.test_plan_service import get_test_plan
from app.services.test_case_design_service import get_design
from app.services.test_execution_service import get_execution_run
from app.services.defect_service import get_defect_report

router = APIRouter(prefix="/api/comprehensive-reports", tags=["综合报告"])


@router.post("/generate")
async def generate_report():
    """生成综合测试报告"""
    # 收集所有相关数据
    req_texts = []
    for doc in requirement_service.list_requirements():
        req_texts.append(f"# {doc.title}\n{doc.content[:2000]}")

    src_summaries = []
    for s in list_source_files():
        info = get_source_code_by_id(s.get("id", ""))
        if info:
            src_summaries.append(f"文件: {info.filename}\n{info.source_code[:1000]}")

    plan_text = ""
    from app.services.test_plan_service import list_test_plans
    plans = list_test_plans()
    if plans:
        plan = get_test_plan(plans[0].id)
        if plan:
            plan_text = plan.content[:2000]

    case_summary = ""
    from app.services.test_case_design_service import list_designs
    designs = list_designs()
    if designs:
        d = get_design(designs[0]["id"])
        if d:
            phases = {"unit": 0, "integration": 0, "system": 0, "acceptance": 0}
            for c in d["cases"]:
                p = c.test_phase.value
                phases[p] = phases.get(p, 0) + 1
            case_summary = f"共{len(d['cases'])}条用例：单元{phases['unit']}、集成{phases['integration']}、系统{phases['system']}、验收{phases['acceptance']}"

    execution_summary = ""
    from app.services.test_execution_service import list_execution_runs
    runs = list_execution_runs()
    if runs:
        run = get_execution_run(runs[0].id)
        if run:
            execution_summary = f"执行{runs[0].id[:8]}：总数{run.total}，通过{run.passed}，失败{run.failed}，通过率{run.pass_rate}%"

    defect_summary = ""
    from app.services.defect_service import list_defect_reports
    defect_reports = list_defect_reports()
    if defect_reports:
        dr = get_defect_report(defect_reports[0].id)
        if dr:
            defect_summary = dr.summary

    try:
        report = await comprehensive_report_service.generate_comprehensive_report(
            requirement_texts=req_texts,
            source_summaries=src_summaries,
            test_plan_text=plan_text,
            test_case_summary=case_summary,
            execution_summary=execution_summary,
            defect_summary=defect_summary,
        )
        return APIResponse(
            success=True,
            message="综合测试报告生成成功",
            data={"report": report.model_dump(mode="json")},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败: {e}")


@router.get("/")
async def list_reports():
    """获取所有综合报告"""
    reports = comprehensive_report_service.list_reports()
    return APIResponse(
        success=True,
        message=f"共{len(reports)}个报告",
        data={"reports": [r.model_dump(mode="json") for r in reports]},
    )


@router.get("/{report_id}")
async def get_report(report_id: str):
    """获取单个综合报告"""
    report = comprehensive_report_service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data={"report": report.model_dump(mode="json")},
    )


@router.delete("/{report_id}")
async def delete_report(report_id: str):
    """删除综合报告"""
    ok = comprehensive_report_service.delete_report(report_id)
    if not ok:
        raise HTTPException(status_code=404, detail="报告不存在")
    return APIResponse(success=True, message="报告已删除", data={"deleted_id": report_id})


@router.get("/{report_id}/download")
async def download_report(report_id: str):
    """下载综合测试报告"""
    content = comprehensive_report_service.get_download_content(report_id)
    if not content:
        raise HTTPException(status_code=404, detail="报告不存在")
    return StreamingResponse(
        io.BytesIO(content.encode("utf-8")),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=QA综合测试报告-{report_id[:8]}.md"},
    )
