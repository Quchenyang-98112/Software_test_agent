"""报告 API"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.schemas import APIResponse
from app.services.report_generator import load_report, list_reports, rename_report, delete_report

router = APIRouter(prefix="/api/reports", tags=["报告"])


class RenameReportRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="新的报告名称")


@router.get("/")
async def get_all_reports():
    """获取所有报告列表"""
    reports = list_reports()
    return APIResponse(
        success=True,
        message=f"共 {len(reports)} 份报告",
        data={"reports": [r.model_dump(mode="json") for r in reports]},
    )


@router.get("/{report_id}")
async def get_report(report_id: str):
    """获取单份报告详情"""
    report = load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data=report.model_dump(mode="json"),
    )


@router.patch("/{report_id}/rename")
async def rename_report_endpoint(report_id: str, body: RenameReportRequest):
    """重命名报告"""
    report = rename_report(report_id, body.name)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    return APIResponse(
        success=True,
        message="重命名成功",
        data=report.model_dump(mode="json"),
    )


@router.delete("/{report_id}")
async def remove_report(report_id: str):
    """删除报告"""
    report = load_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    deleted = delete_report(report_id)
    return APIResponse(
        success=deleted,
        message="报告已删除" if deleted else "删除失败",
        data={"report_id": report_id},
    )
