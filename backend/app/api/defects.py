"""测试缺陷管理 API"""
from __future__ import annotations

import json
import csv
import io
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse
from app.services import defect_service, test_execution_service

router = APIRouter(prefix="/api/defects", tags=["缺陷管理"])


@router.post("/generate/{run_id}")
async def generate_defect_report(run_id: str):
    """根据执行结果生成缺陷报告"""
    run = test_execution_service.get_execution_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    
    try:
        report = await defect_service.generate_defect_report(execution_run=run)
        return APIResponse(
            success=True,
            message=f"缺陷报告生成成功，共{report.total_defects}个缺陷",
            data={"report": report.model_dump(mode="json")},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败: {e}")


@router.get("/")
async def list_defect_reports():
    """获取所有缺陷报告"""
    reports = defect_service.list_defect_reports()
    return APIResponse(
        success=True,
        message=f"共{len(reports)}个缺陷报告",
        data={"reports": [r.model_dump(mode="json") for r in reports]},
    )


@router.get("/{report_id}")
async def get_defect_report(report_id: str):
    """获取单个缺陷报告"""
    report = defect_service.get_defect_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="缺陷报告不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data={"report": report.model_dump(mode="json")},
    )


@router.delete("/{report_id}")
async def delete_defect_report(report_id: str):
    """删除缺陷报告"""
    ok = defect_service.delete_defect_report(report_id)
    if not ok:
        raise HTTPException(status_code=404, detail="缺陷报告不存在")
    return APIResponse(success=True, message="缺陷报告已删除", data={"deleted_id": report_id})


@router.get("/{report_id}/download")
async def download_defect_report(report_id: str):
    """下载缺陷报告"""
    report = defect_service.get_defect_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="缺陷报告不存在")
    
    content = f"""# {report.title}

## 缺陷摘要
{report.summary}

## 缺陷统计
| 严重程度 | 数量 |
|---------|------|
| 致命 | {report.critical_count} |
| 严重 | {report.major_count} |
| 一般 | {report.minor_count} |
| 轻微 | {report.trivial_count} |
| **合计** | **{report.total_defects}** |

## 缺陷详情

| 编号 | 用例 | 阶段 | 严重程度 | 描述 | 状态 |
|------|------|------|---------|------|------|
"""
    for d in report.defects:
        content += f"| {d.case_number} | {d.case_title} | {d.test_phase.value} | {d.severity.value} | {d.description} | {d.status} |\n"
    
    content += f"\n---\n\n{report.content}"
    
    return StreamingResponse(
        io.BytesIO(content.encode("utf-8")),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=缺陷报告-{report_id[:8]}.md"},
    )
