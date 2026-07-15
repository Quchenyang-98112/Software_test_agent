"""需求文档管理 API"""
from __future__ import annotations

import json
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse
from app.services import requirement_service

router = APIRouter(prefix="/api/requirements", tags=["需求文档"])


@router.post("/upload")
async def upload_requirement(
    file: UploadFile = File(...),
    title: str = Form(""),
    source: str = Form("manual"),
):
    """上传需求文档"""
    try:
        content = (await file.read()).decode("utf-8")
        doc_title = title or file.filename.rsplit(".", 1)[0]
        doc = requirement_service.save_requirement(
            title=doc_title,
            filename=file.filename or "unknown",
            content=content,
            source=source,
        )
        return APIResponse(
            success=True,
            message="需求文档上传成功",
            data={"document": doc.model_dump(mode="json")},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/")
async def list_requirements():
    """获取所有需求文档列表"""
    docs = requirement_service.list_requirements()
    return APIResponse(
        success=True,
        message=f"共{len(docs)}个需求文档",
        data={"documents": [d.model_dump(mode="json") for d in docs]},
    )


@router.get("/{doc_id}")
async def get_requirement(doc_id: str):
    """获取单个需求文档详情"""
    doc = requirement_service.get_requirement(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="需求文档不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data={"document": doc.model_dump(mode="json")},
    )


@router.delete("/{doc_id}")
async def delete_requirement(doc_id: str):
    """删除需求文档"""
    ok = requirement_service.delete_requirement(doc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="需求文档不存在")
    return APIResponse(success=True, message="需求文档已删除", data={"deleted_id": doc_id})


@router.patch("/{doc_id}")
async def update_requirement(doc_id: str, title: str = Form(None), content: str = Form(None)):
    """更新需求文档"""
    doc = requirement_service.update_requirement(doc_id, title=title, content=content)
    if not doc:
        raise HTTPException(status_code=404, detail="需求文档不存在")
    return APIResponse(
        success=True,
        message="更新成功",
        data={"document": doc.model_dump(mode="json")},
    )


@router.get("/{doc_id}/download")
async def download_requirement(doc_id: str):
    """下载需求文档"""
    doc = requirement_service.get_requirement(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="需求文档不存在")
    return StreamingResponse(
        iter([doc.content]),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={doc.filename}"},
    )
