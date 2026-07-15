"""用例设计 API — 结构化9列用例表格"""
from __future__ import annotations

import json
import csv
import io
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import (
    APIResponse, TestCaseDesignRequest, StructuredTestCaseCreate
)
from app.services import test_case_design_service, requirement_service
from app.services.code_analyzer import analyze_source_code, get_source_code_by_id, list_source_files
from app.services.test_plan_service import get_test_plan

router = APIRouter(prefix="/api/test-case-design", tags=["用例设计"])


@router.post("/generate")
async def generate_test_case_design(request: TestCaseDesignRequest):
    """生成结构化测试用例设计（非流式）"""
    # 获取源码内容和分析
    source_code_map = {}
    source_analysis_map = {}
    
    sources = list_source_files()
    for s in sources:
        fid = s.get("id", "")
        if request.source_file_ids and fid not in request.source_file_ids:
            continue
        source_info = get_source_code_by_id(fid)
        if source_info:
            source_code_map[fid] = source_info.source_code
            analysis = analyze_source_code(source_info.source_code, source_info.filename)
            source_analysis_map[fid] = analysis.model_dump(mode="json")

    # 获取需求文档
    req_texts = []
    for req_id in request.requirement_ids:
        doc = requirement_service.get_requirement(req_id)
        if doc:
            req_texts.append(doc.content)

    # 获取测试计划
    plan_text = ""
    if request.test_plan_id:
        plan = get_test_plan(request.test_plan_id)
        if plan:
            plan_text = plan.content

    try:
        result = await test_case_design_service.generate_structured_cases(
            request=request,
            source_code_map=source_code_map,
            source_analysis_map=source_analysis_map,
            requirement_texts=req_texts,
            test_plan_text=plan_text,
        )
        return APIResponse(
            success=True,
            message=f"用例设计完成，共{result.total}条",
            data=result.model_dump(mode="json"),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败: {e}")


@router.post("/generate-stream")
async def generate_test_case_design_stream(request: TestCaseDesignRequest):
    """流式生成用例设计（SSE）"""
    source_code_map = {}
    source_analysis_map = {}
    
    sources = list_source_files()
    for s in sources:
        fid = s.get("id", "")
        if request.source_file_ids and fid not in request.source_file_ids:
            continue
        source_info = get_source_code_by_id(fid)
        if source_info:
            source_code_map[fid] = source_info.source_code
            analysis = analyze_source_code(source_info.source_code, source_info.filename)
            source_analysis_map[fid] = analysis.model_dump(mode="json")

    req_texts = []
    for req_id in request.requirement_ids:
        doc = requirement_service.get_requirement(req_id)
        if doc:
            req_texts.append(doc.content)

    plan_text = ""
    if request.test_plan_id:
        plan = get_test_plan(request.test_plan_id)
        if plan:
            plan_text = plan.content

    async def _stream():
        async for event in test_case_design_service.generate_structured_cases_stream(
            request=request,
            source_code_map=source_code_map,
            source_analysis_map=source_analysis_map,
            requirement_texts=req_texts,
            test_plan_text=plan_text,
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
async def list_designs():
    """获取所有用例设计列表"""
    designs = test_case_design_service.list_designs()
    return APIResponse(
        success=True,
        message=f"共{len(designs)}个用例设计",
        data={"designs": designs},
    )


@router.get("/{design_id}")
async def get_design(design_id: str):
    """获取单个用例设计"""
    design = test_case_design_service.get_design(design_id)
    if not design:
        raise HTTPException(status_code=404, detail="用例设计不存在")
    cases_json = [c.model_dump(mode="json") for c in design["cases"]]
    return APIResponse(
        success=True,
        message=f"获取成功，{len(cases_json)}条用例",
        data={"id": design["id"], "cases": cases_json, "updated_at": design["updated_at"]},
    )


@router.delete("/{design_id}")
async def delete_design(design_id: str):
    """删除用例设计"""
    ok = test_case_design_service.delete_design(design_id)
    if not ok:
        raise HTTPException(status_code=404, detail="用例设计不存在")
    return APIResponse(success=True, message="用例设计已删除", data={"deleted_id": design_id})


@router.post("/{design_id}/cases")
async def add_case(design_id: str, case: StructuredTestCaseCreate):
    """添加用例到设计"""
    result = test_case_design_service.add_case(design_id, case)
    if not result:
        raise HTTPException(status_code=404, detail="用例设计不存在")
    return APIResponse(
        success=True,
        message="用例添加成功",
        data={"case": result.model_dump(mode="json")},
    )


@router.put("/{design_id}/cases/{case_id}")
async def update_case(design_id: str, case_id: str, case: StructuredTestCaseCreate):
    """更新某条用例"""
    result = test_case_design_service.update_case(design_id, case_id, case)
    if not result:
        raise HTTPException(status_code=404, detail="用例或设计不存在")
    return APIResponse(
        success=True,
        message="用例更新成功",
        data={"case": result.model_dump(mode="json")},
    )


@router.delete("/{design_id}/cases/{case_id}")
async def delete_case(design_id: str, case_id: str):
    """删除某条用例"""
    ok = test_case_design_service.delete_case(design_id, case_id)
    if not ok:
        raise HTTPException(status_code=404, detail="用例或设计不存在")
    return APIResponse(success=True, message="用例已删除", data={"deleted_id": case_id})


@router.get("/{design_id}/download")
async def download_design_csv(design_id: str):
    """下载用例设计为CSV"""
    design = test_case_design_service.get_design(design_id)
    if not design:
        raise HTTPException(status_code=404, detail="用例设计不存在")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "用例编号", "用例阶段", "用例标题", "项目/模块", "优先级",
        "前置条件", "测试步骤", "测试数据", "预期结果",
        "测试类型", "HTTP方法", "URL", "期望状态码",
    ])
    for case in design["cases"]:
        writer.writerow([
            case.case_number, case.test_phase.value, case.case_title,
            case.module, case.priority.value, case.preconditions,
            case.test_steps, case.test_data, case.expected_result,
            case.test_type, case.method, case.url, case.expected_status,
        ])
    
    csv_bytes = output.getvalue().encode("utf-8-sig")
    filename = f"用例设计-{design_id[:8]}.csv"
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
