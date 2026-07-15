"""测试计划生成服务 — 基于 LLM 驱动的测试计划书生成"""
from __future__ import annotations

import os
import json
import uuid
import re
from datetime import datetime, timezone, timedelta

from app.models.schemas import TestPlan, TestPlanGenerateRequest
from app.services.llm_service import chat_async

TEST_PLANS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "test_plans")
os.makedirs(TEST_PLANS_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_test_plan(plan: TestPlan) -> TestPlan:
    """持久化测试计划"""
    filepath = os.path.join(TEST_PLANS_DIR, f"{plan.id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(plan.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
    return plan


def get_test_plan(plan_id: str) -> TestPlan | None:
    """获取测试计划"""
    filepath = os.path.join(TEST_PLANS_DIR, f"{plan_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return TestPlan(**data)


def list_test_plans() -> list[TestPlan]:
    """列出所有测试计划"""
    plans = []
    if not os.path.exists(TEST_PLANS_DIR):
        return plans
    for filename in os.listdir(TEST_PLANS_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(TEST_PLANS_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            plans.append(TestPlan(**data))
    plans.sort(key=lambda p: p.generated_at, reverse=True)
    return plans


def delete_test_plan(plan_id: str) -> bool:
    """删除测试计划"""
    filepath = os.path.join(TEST_PLANS_DIR, f"{plan_id}.json")
    if not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


async def generate_test_plan(request: TestPlanGenerateRequest, requirement_contents: list[str], source_summaries: list[str]) -> TestPlan:
    """使用 LLM 生成测试计划书"""
    
    # 构建上下文
    req_text = "\n\n".join([f"### 需求文档 {i+1}\n{c[:3000]}" for i, c in enumerate(requirement_contents)])
    src_text = "\n\n".join([f"### 源码 {i+1}\n{s[:3000]}" for i, s in enumerate(source_summaries)])
    
    constraints_text = request.constraints or "无特殊约束"
    scope_text = request.test_scope or "全量功能测试"
    strategy_text = request.test_strategy or "comprehensive"
    
    system_prompt = """你是一位资深的软件测试架构师，擅长编写专业、全面、结构化的测试计划书。
请使用中文输出，内容必须专业、完整、可操作。"""

    prompt = f"""请根据以下信息，编写一份专业的软件测试计划书：

## 需求文档内容
{req_text if req_text else "（未提供需求文档）"}

## 源码摘要
{src_text if src_text else "（未提供源码）"}

## 约束条件
{constraints_text}

## 测试范围
{scope_text}

## 测试策略
{strategy_text}

请按以下结构输出测试计划书（使用 Markdown 格式）：

# 测试计划书

## 1. 测试目标
明确本次测试的目标和目的

## 2. 测试范围
- 包含的功能模块
- 不包含的部分

## 3. 测试策略
- 测试方法（黑盒/白盒/灰盒）
- 测试类型（功能/性能/安全/兼容性等）
- 测试阶段划分（单元/集成/系统/验收）

## 4. 测试资源
- 人力资源
- 硬件/软件环境
- 测试工具

## 5. 测试进度
- 各阶段时间安排
- 里程碑定义

## 6. 风险评估
- 潜在风险
- 应对措施

## 7. 测试标准
- 入口标准
- 出口标准
- 通过/失败标准

## 8. 交付物
列出所有测试交付物清单

请确保内容详实、专业、可直接用于指导测试工作。"""

    content = await chat_async(prompt=prompt, system_prompt=system_prompt, temperature=0.3, max_tokens=4096)
    
    # 提取标题
    title_match = re.search(r'#\s*(.+?)(?:\n|$)', content)
    title = title_match.group(1).strip() if title_match else f"测试计划书-{datetime.now(_get_tz()).strftime('%Y%m%d-%H%M%S')}"
    
    plan = TestPlan(
        id=str(uuid.uuid4()),
        title=title,
        version="1.0",
        content=content,
        test_scope=scope_text,
        test_strategy=strategy_text,
        constraints=constraints_text,
        requirement_ids=request.requirement_ids,
        source_file_ids=request.source_file_ids,
        generated_at=datetime.now(_get_tz()),
        status="draft",
    )
    
    return save_test_plan(plan)


async def generate_test_plan_stream(request: TestPlanGenerateRequest, requirement_contents: list[str], source_summaries: list[str]):
    """流式生成测试计划书（SSE）"""
    req_text = "\n\n".join([f"### 需求文档 {i+1}\n{c[:3000]}" for i, c in enumerate(requirement_contents)])
    src_text = "\n\n".join([f"### 源码 {i+1}\n{s[:3000]}" for i, s in enumerate(source_summaries)])
    constraints_text = request.constraints or "无特殊约束"
    scope_text = request.test_scope or "全量功能测试"
    strategy_text = request.test_strategy or "comprehensive"
    
    system_prompt = """你是一位资深的软件测试架构师，擅长编写专业、全面、结构化的测试计划书。
请使用中文输出，内容必须专业、完整、可操作。"""
    
    prompt = f"""请根据以下信息，编写一份专业的软件测试计划书：

## 需求文档内容
{req_text if req_text else "（未提供需求文档）"}

## 源码摘要
{src_text if src_text else "（未提供源码）"}

## 约束条件
{constraints_text}

## 测试范围
{scope_text}

## 测试策略
{strategy_text}

请按以下结构输出测试计划书（使用 Markdown 格式）：

# 测试计划书

## 1. 测试目标
...

## 2. 测试范围
...

## 3. 测试策略
...

## 4. 测试资源
...

## 5. 测试进度
...

## 6. 风险评估
...

## 7. 测试标准
...

## 8. 交付物
...

请确保内容详实、专业、可直接用于指导测试工作。"""

    from app.services.llm_service import chat_async_stream
    
    full_content = ""
    yield {"event": "stage", "data": json.dumps({"stage": "planning", "message": "正在分析需求与源码，生成测试计划..."}, ensure_ascii=False)}
    
    async for chunk in chat_async_stream(prompt=prompt, system_prompt=system_prompt, temperature=0.3, max_tokens=4096):
        full_content += chunk
        yield {"event": "thinking_chunk", "data": json.dumps({"chunk": chunk}, ensure_ascii=False)}
    
    # 提取标题
    title_match = re.search(r'#\s*(.+?)(?:\n|$)', full_content)
    title = title_match.group(1).strip() if title_match else f"测试计划书-{datetime.now(_get_tz()).strftime('%Y%m%d-%H%M%S')}"
    
    plan = TestPlan(
        id=str(uuid.uuid4()),
        title=title,
        version="1.0",
        content=full_content,
        test_scope=scope_text,
        test_strategy=strategy_text,
        constraints=constraints_text,
        requirement_ids=request.requirement_ids,
        source_file_ids=request.source_file_ids,
        generated_at=datetime.now(_get_tz()),
        status="draft",
    )
    
    saved = save_test_plan(plan)
    yield {"event": "result", "data": json.dumps(saved.model_dump(mode="json"), ensure_ascii=False)}
    yield {"event": "done", "data": json.dumps({"message": "测试计划书生成完成"}, ensure_ascii=False)}
