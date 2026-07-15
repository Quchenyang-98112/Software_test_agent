"""需求文档管理服务"""
from __future__ import annotations

import os
import json
import uuid
from datetime import datetime, timezone, timedelta

from app.models.schemas import RequirementDocument

REQUIREMENTS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "requirements")
os.makedirs(REQUIREMENTS_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_requirement(title: str, filename: str, content: str, source: str = "manual") -> RequirementDocument:
    """保存需求文档"""
    doc_id = str(uuid.uuid4())
    now = datetime.now(_get_tz())
    
    doc = RequirementDocument(
        id=doc_id,
        title=title,
        filename=filename,
        content=content,
        source=source,
        uploaded_at=now,
    )
    
    filepath = os.path.join(REQUIREMENTS_DIR, f"{doc_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(doc.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    
    return doc


def get_requirement(doc_id: str) -> RequirementDocument | None:
    """获取需求文档"""
    filepath = os.path.join(REQUIREMENTS_DIR, f"{doc_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return RequirementDocument(**data)


def list_requirements() -> list[RequirementDocument]:
    """列出所有需求文档"""
    docs = []
    if not os.path.exists(REQUIREMENTS_DIR):
        return docs
    for filename in os.listdir(REQUIREMENTS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(REQUIREMENTS_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            docs.append(RequirementDocument(**data))
    docs.sort(key=lambda d: d.uploaded_at, reverse=True)
    return docs


def delete_requirement(doc_id: str) -> bool:
    """删除需求文档"""
    filepath = os.path.join(REQUIREMENTS_DIR, f"{doc_id}.json")
    if not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


def update_requirement(doc_id: str, title: str | None = None, content: str | None = None) -> RequirementDocument | None:
    """更新需求文档"""
    doc = get_requirement(doc_id)
    if not doc:
        return None
    if title is not None:
        doc.title = title
    if content is not None:
        doc.content = content
    filepath = os.path.join(REQUIREMENTS_DIR, f"{doc_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(doc.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    return doc
