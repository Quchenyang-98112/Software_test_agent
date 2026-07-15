"""测试计划管理 API"""
from __future__ import annotations

import json
import asyncio
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse, TestPlanGenerateRequest
from app.services import test_plan_service, requirement_service
from app.services.code_analyzer import get_source_code_by_id

router = APIRouter(prefix="/api/test-plans", tags=["测试计划"])


@router.post("/generate")
async def generate_test_plan(request: TestPlanGenerateRequest):
    """生成测试计划书（非流式）"""
    # 获取需求文档内容
    req_contents = []
    for req_id in request.requirement_ids:
        doc = requirement_service.get_requirement(req_id)
        if doc:
            req_contents.append(doc.content)

    # 获取源码摘要
    src_summaries = []
    for file_id in request.source_file_ids:
        source_info = get_source_code_by_id(file_id)
        if source_info:
            src_summaries.append(f"文件: {source_info.filename}\n{source_info.source_code[:2000]}")

    try:
        plan = await test_plan_service.generate_test_plan(
            request=request,
            requirement_contents=req_contents,
            source_summaries=src_summaries,
        )
        return APIResponse(
            success=True,
            message="测试计划书生成成功",
            data={"plan": plan.model_dump(mode="json")},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败: {e}")


@router.post("/generate-stream")
async def generate_test_plan_stream(request: TestPlanGenerateRequest):
    """流式生成测试计划书（SSE）"""
    req_contents = []
    for req_id in request.requirement_ids:
        doc = requirement_service.get_requirement(req_id)
        if doc:
            req_contents.append(doc.content)

    src_summaries = []
    for file_id in request.source_file_ids:
        source_info = get_source_code_by_id(file_id)
        if source_info:
            src_summaries.append(f"文件: {source_info.filename}\n{source_info.source_code[:2000]}")

    async def _stream():
        async for event in test_plan_service.generate_test_plan_stream(
            request=request,
            requirement_contents=req_contents,
            source_summaries=src_summaries,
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


@router.get("/")
async def list_test_plans():
    """获取所有测试计划列表"""
    plans = test_plan_service.list_test_plans()
    return APIResponse(
        success=True,
        message=f"共{len(plans)}个测试计划",
        data={"plans": [p.model_dump(mode="json") for p in plans]},
    )


@router.get("/{plan_id}")
async def get_test_plan(plan_id: str):
    """获取单个测试计划"""
    plan = test_plan_service.get_test_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="测试计划不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data={"plan": plan.model_dump(mode="json")},
    )


@router.delete("/{plan_id}")
async def delete_test_plan(plan_id: str):
    """删除测试计划"""
    ok = test_plan_service.delete_test_plan(plan_id)
    if not ok:
        raise HTTPException(status_code=404, detail="测试计划不存在")
    return APIResponse(success=True, message="测试计划已删除", data={"deleted_id": plan_id})


@router.get("/{plan_id}/download")
async def download_test_plan(plan_id: str):
    """下载测试计划书（Markdown格式）"""
    plan = test_plan_service.get_test_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="测试计划不存在")
    filename = f"测试计划书-{plan.title}.md"
    return StreamingResponse(
        iter([plan.content]),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
