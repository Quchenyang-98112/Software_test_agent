"""测试执行 API — 分阶段执行（单元/集成/系统/验收）"""
from __future__ import annotations

import json
import csv
import io
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse, TestExecutionRequest
from app.services import test_execution_service, test_case_design_service

router = APIRouter(prefix="/api/test-execution", tags=["测试执行"])


@router.post("/run-stream")
async def run_phased_tests_stream(request: TestExecutionRequest):
    """分阶段流式执行测试用例（SSE）"""
    all_cases = []
    
    # 如果没有指定case_ids，获取所有用例设计中的用例
    designs = test_case_design_service.list_designs()
    if request.case_ids:
        # 从所有设计中查找指定ID的用例
        for design in designs:
            d = test_case_design_service.get_design(design["id"])
            if d:
                for c in d["cases"]:
                    if c.id in request.case_ids:
                        all_cases.append(c)
    else:
        # 使用最新的用例设计
        if designs:
            latest = designs[0]
            d = test_case_design_service.get_design(latest["id"])
            if d:
                all_cases = d["cases"]

    if not all_cases:
        raise HTTPException(status_code=400, detail="没有可执行的用例，请先生成用例设计")

    async def _stream():
        async for event in test_execution_service.execute_phased_tests_stream(
            request=request,
            cases=all_cases,
        ):
            yield f"event: {event['event']}\ndata: {event['data']}\n\n"

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/runs")
async def list_execution_runs():
    """获取所有执行运行记录"""
    runs = test_execution_service.list_execution_runs()
    return APIResponse(
        success=True,
        message=f"共{len(runs)}条执行记录",
        data={"runs": [r.model_dump(mode="json") for r in runs]},
    )


@router.get("/runs/{run_id}")
async def get_execution_run(run_id: str):
    """获取单次执行详情"""
    run = test_execution_service.get_execution_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data={"run": run.model_dump(mode="json")},
    )


@router.get("/runs/{run_id}/logs/download")
async def download_execution_logs(run_id: str):
    """下载执行日志"""
    run = test_execution_service.get_execution_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    
    # 格式化日志
    lines = ["# 测试执行日志\n", f"## 运行ID: {run.id}\n", f"## 时间: {run.started_at}\n\n"]
    for log in run.logs:
        ts = log.timestamp.strftime("%H:%M:%S") if log.timestamp else ""
        lines.append(f"[{ts}] [{log.level.upper()}] [{log.phase.value}] {log.message}\n")
    
    content = "".join(lines)
    return StreamingResponse(
        io.BytesIO(content.encode("utf-8")),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=execution-log-{run_id[:8]}.log"},
    )


@router.get("/runs/{run_id}/results/download")
async def download_execution_results(run_id: str):
    """下载执行结果CSV"""
    run = test_execution_service.get_execution_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "用例编号", "用例标题", "测试阶段", "执行状态", "耗时(ms)",
        "实际状态码", "实际响应", "错误信息", "执行时间",
    ])
    for r in run.results:
        writer.writerow([
            r.case_number, r.case_title, r.test_phase.value, r.status.value,
            r.duration_ms, r.actual_status or "", r.actual_response or "",
            r.error_message or "", r.executed_at.isoformat() if r.executed_at else "",
        ])
    
    csv_bytes = output.getvalue().encode("utf-8-sig")
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": f"attachment; filename=execution-result-{run_id[:8]}.csv"},
    )
