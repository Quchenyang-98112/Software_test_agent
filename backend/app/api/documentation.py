"""文档 API"""
import uuid
import os
import json
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, UploadFile, File

from app.models.schemas import (
    APIResponse,
    DocumentGenerateRequest,
    DocType,
    Document,
)
from app.services.doc_generator import (
    generate_document,
    load_document,
    list_documents,
    DOCS_DIR,
)

router = APIRouter(prefix="/api/docs", tags=["文档"])


@router.post("/generate")
async def create_document(req: DocumentGenerateRequest):
    """生成文档"""
    doc = await generate_document(req.doc_type, req.version)
    return APIResponse(
        success=True,
        message=f"文档《{doc.title}》生成成功",
        data=doc.model_dump(mode="json"),
    )


@router.post("/generate-with-analysis")
async def create_document_with_analysis(req: DocumentGenerateRequest, source_analysis: dict | None = None):
    """基于源码分析生成文档"""
    doc = await generate_document(req.doc_type, req.version, source_analysis)
    return APIResponse(
        success=True,
        message=f"文档《{doc.title}》基于源码分析生成成功",
        data=doc.model_dump(mode="json"),
    )


@router.post("/upload")
async def upload_document(file: UploadFile = File(...), title: str = ""):
    """上传自定义文档"""
    content = await file.read()
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码的文本文件")

    tz = timezone(timedelta(hours=8))
    doc_id = str(uuid.uuid4())
    doc_title = title or file.filename or "上传文档"

    doc = Document(
        id=doc_id,
        doc_type=DocType.USER_GUIDE,
        title=doc_title,
        version="1.0.0",
        content=text,
        generated_at=datetime.now(tz),
    )

    doc_path = os.path.join(DOCS_DIR, f"{doc_id}.json")
    with open(doc_path, "w", encoding="utf-8") as f:
        json.dump(doc.model_dump(mode="json"), f, ensure_ascii=False, indent=2)

    return APIResponse(
        success=True,
        message=f"文档《{doc_title}》上传成功",
        data=doc.model_dump(mode="json"),
    )


@router.get("/")
async def get_all_docs():
    """获取所有文档列表"""
    docs = list_documents()
    return APIResponse(
        success=True,
        message=f"共 {len(docs)} 篇文档",
        data={"documents": [d.model_dump(mode="json") for d in docs]},
    )


@router.get("/{doc_id}")
async def get_doc(doc_id: str):
    """获取单篇文档详情"""
    doc = load_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return APIResponse(
        success=True,
        message="获取成功",
        data=doc.model_dump(mode="json"),
    )


@router.delete("/{doc_id}")
async def delete_doc(doc_id: str):
    """删除文档"""
    doc_path = os.path.join(DOCS_DIR, f"{doc_id}.json")
    if not os.path.exists(doc_path):
        raise HTTPException(status_code=404, detail="文档不存在")
    os.remove(doc_path)
    return APIResponse(
        success=True,
        message=f"文档已删除",
        data={"deleted_id": doc_id},
    )

