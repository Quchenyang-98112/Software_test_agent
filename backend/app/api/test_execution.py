"""测试执行 API"""
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.models.schemas import APIResponse
from app.services.test_runner import (
    run_all_tests,
    get_test_run,
    get_all_test_runs,
    get_current_stage,
)
from app.services.report_generator import generate_report

router = APIRouter(prefix="/api/tests", tags=["测试执行"])


@router.post("/run")
async def execute_tests(background_tasks: BackgroundTasks, target_url: str = Query(default="http://localhost:8000", description="测试目标URL")):
    """触发全部测试执行"""
    try:
        test_run = await run_all_tests(base_url=target_url)
        # 自动生成报告
        report = generate_report(test_run)
        return APIResponse(
            success=True,
            message=f"测试执行完成, 通过率 {test_run.pass_rate}%",
            data={
                "run_id": test_run.id,
                "report_id": report.id,
                "pass_rate": test_run.pass_rate,
                "total": test_run.total,
                "passed": test_run.passed,
                "failed": test_run.failed,
                "ready_for_approval": report.ready_for_approval,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"测试执行失败: {str(e)}")


@router.get("/{run_id}")
async def get_run_detail(run_id: str):
    """获取某次测试运行详情"""
    test_run = get_test_run(run_id)
    if not test_run:
        raise HTTPException(status_code=404, detail="测试运行不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data=test_run.model_dump(mode="json"),
    )


@router.get("/")
async def list_runs():
    """获取所有测试运行历史"""
    runs = get_all_test_runs()
    return APIResponse(
        success=True,
        message=f"共 {len(runs)} 条记录",
        data={"runs": [r.model_dump(mode="json") for r in runs]},
    )


@router.get("/stage/current")
async def current_stage():
    """获取当前流水线阶段"""
    return APIResponse(
        success=True,
        message="当前流水线阶段",
        data={"stage": get_current_stage().value},
    )
