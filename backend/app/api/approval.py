"""审批流 API — 人工审批上线"""
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException

from app.models.schemas import (
    APIResponse,
    ApprovalRequest,
    ApprovalResponse,
    ApprovalStatus,
    PipelineStage,
)
from app.services.report_generator import load_report
from app.services.doc_generator import generate_document, DocType
from app.services.test_runner import set_current_stage

router = APIRouter(prefix="/api/approval", tags=["审批"])

# 审批记录存储
_approvals: dict[str, ApprovalResponse] = {}


@router.post("/approve")
async def approve_release(req: ApprovalRequest):
    """同意上线 — 人工审批通过"""
    # 验证报告存在且100%通过
    report = load_report(req.run_id)
    if not report:
        # 也尝试用 short_id 查找
        from app.services.report_generator import list_reports
        all_reports = list_reports()
        report = next((r for r in all_reports if r.summary.run_id == req.run_id), None)

        if not report:
            raise HTTPException(status_code=404, detail="未找到对应的测试报告，请先执行测试")

    if not report.is_100_percent_pass:
        raise HTTPException(
            status_code=400,
            detail=f"测试未100%通过（当前通过率 {report.summary.pass_rate}%），无法审批上线",
        )

    # 创建审批记录
    tz = timezone(timedelta(hours=8))
    approval_id = str(uuid.uuid4())
    approval = ApprovalResponse(
        id=approval_id,
        run_id=report.summary.run_id,
        report_id=report.id,
        status=ApprovalStatus.APPROVED,
        approver=req.approver,
        comments=req.comments or "审批通过，同意上线",
        approved_at=datetime.now(tz),
        pipeline_stage=PipelineStage.MERGE_DEPLOY,
    )
    _approvals[approval.id] = approval

    # 模拟：合入主干 + 自动部署
    set_current_stage(PipelineStage.MERGE_DEPLOY)
    # 自动生成文档
    dev_doc = generate_document(DocType.DEV_MANUAL, "1.0.0")
    user_doc = generate_document(DocType.USER_GUIDE, "1.0.0")

    return APIResponse(
        success=True,
        message="✅ 审批通过！代码已合入主干并自动部署。开发手册与用户说明已自动更新。",
        data={
            "approval": approval.model_dump(mode="json"),
            "deployment": {
                "status": "deployed",
                "branch": "main",
                "deployed_at": datetime.now(tz).isoformat(),
            },
            "documents": {
                "dev_manual_id": dev_doc.id,
                "user_guide_id": user_doc.id,
            },
        },
    )


@router.get("/{approval_id}")
async def get_approval(approval_id: str):
    """查询审批记录"""
    approval = _approvals.get(approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail="审批记录不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data=approval.model_dump(mode="json"),
    )


@router.get("/")
async def list_approvals():
    """列出所有审批记录"""
    return APIResponse(
        success=True,
        message=f"共 {len(_approvals)} 条记录",
        data={"approvals": [a.model_dump(mode="json") for a in _approvals.values()]},
    )
