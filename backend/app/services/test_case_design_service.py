"""用例设计服务 — 静态分析 + LLM 动态生成，输出9列结构化用例"""
from __future__ import annotations

import os
import json
import uuid
import re
from datetime import datetime, timezone, timedelta

from app.models.schemas import (
    StructuredTestCase, StructuredTestCaseCreate, TestCaseDesignRequest,
    TestCaseDesignResult, TestPhase, Priority,
)
from app.services.llm_service import chat_async, chat_async_stream

DESIGN_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "test_case_designs")
os.makedirs(DESIGN_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_design(design_id: str, cases: list[StructuredTestCase]) -> str:
    """保存用例设计"""
    filepath = os.path.join(DESIGN_DIR, f"{design_id}.json")
    data = {
        "id": design_id,
        "cases": [c.model_dump(mode="json") for c in cases],
        "updated_at": datetime.now(_get_tz()).isoformat(),
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return design_id


def get_design(design_id: str) -> dict | None:
    """获取用例设计"""
    filepath = os.path.join(DESIGN_DIR, f"{design_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["cases"] = [StructuredTestCase(**c) for c in data.get("cases", [])]
    return data


def list_designs() -> list[dict]:
    """列出所有用例设计"""
    designs = []
    if not os.path.exists(DESIGN_DIR):
        return designs
    for filename in os.listdir(DESIGN_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(DESIGN_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            designs.append({
                "id": data["id"],
                "case_count": len(data.get("cases", [])),
                "updated_at": data.get("updated_at", ""),
            })
    designs.sort(key=lambda d: d["updated_at"], reverse=True)
    return designs


def add_case(design_id: str, case: StructuredTestCaseCreate) -> StructuredTestCase | None:
    """添加用例"""
    design = get_design(design_id)
    if design is None:
        return None
    new_case = StructuredTestCase(
        id=str(uuid.uuid4()),
        case_number=case.case_number or f"USER_{len(design['cases'])+1:03d}",
        test_phase=case.test_phase,
        case_title=case.case_title,
        module=case.module,
        priority=case.priority,
        preconditions=case.preconditions,
        test_steps=case.test_steps,
        test_data=case.test_data,
        expected_result=case.expected_result,
        test_type=case.test_type,
        method=case.method,
        url=case.url,
        headers=case.headers,
        body=case.body,
        expected_status=case.expected_status,
        python_code=case.python_code,
        source="manual",
    )
    design["cases"].append(new_case)
    save_design(design_id, [c for c in design["cases"]])
    return new_case


def update_case(design_id: str, case_id: str, update: StructuredTestCaseCreate) -> StructuredTestCase | None:
    """更新用例"""
    design = get_design(design_id)
    if design is None:
        return None
    for i, c in enumerate(design["cases"]):
        if c.id == case_id:
            update_dict = update.model_dump(exclude_unset=True)
            current = c.model_dump(mode="json")
            current.update(update_dict)
            design["cases"][i] = StructuredTestCase(**current)
            save_design(design_id, [c for c in design["cases"]])
            return design["cases"][i]
    return None


def delete_case(design_id: str, case_id: str) -> bool:
    """删除用例"""
    design = get_design(design_id)
    if design is None:
        return False
    new_cases = [c for c in design["cases"] if c.id != case_id]
    if len(new_cases) == len(design["cases"]):
        return False
    save_design(design_id, new_cases)
    return True


def delete_design(design_id: str) -> bool:
    """删除用例设计"""
    filepath = os.path.join(DESIGN_DIR, f"{design_id}.json")
    if not os.path.exists(filepath):
        return False
    os.remove(filepath)
    return True


# ======================== LLM驱动生成 ========================

def _build_structured_prompt(
    source_code: str,
    filename: str,
    analysis: dict,
    requirement_text: str = "",
    test_plan_text: str = "",
    constraints: str = "",
    total_count: int = 50,
) -> str:
    """构建结构化用例生成的 LLM Prompt"""
    funcs = analysis.get("functions", [])
    classes = analysis.get("classes", [])
    apis = analysis.get("api_endpoints", [])
    desc = analysis.get("description", "")

    func_names = [f.get("name", "") for f in funcs] if funcs else []
    class_names = [c.get("name", "") for c in classes] if classes else []

    prompt = f"""你是一位资深的软件测试工程师，请根据以下信息生成完整的测试用例。

## 源码文件: {filename}
## 代码描述: {desc}
## 函数列表: {', '.join(func_names) if func_names else '无'}
## 类列表: {', '.join(class_names) if class_names else '无'}
## API端点: {json.dumps(apis, ensure_ascii=False) if apis else '无'}

## 源代码:
```
{source_code[:4000]}
```

"""
    if requirement_text:
        prompt += f"## 需求文档:\n{requirement_text[:2000]}\n\n"
    if test_plan_text:
        prompt += f"## 测试计划:\n{test_plan_text[:2000]}\n\n"
    if constraints:
        prompt += f"## 附加约束:\n{constraints}\n\n"

    prompt += f"""## 要求
- 请生成 {total_count} 条不同测试用例
- 确保涵盖单元测试、集成测试、系统测试、验收测试四个阶段
- 每个阶段至少生成 {max(2, total_count // 8)} 条用例
- 优先级分布: P0约10%、P1约20%、P2约40%、P3约20%、P4约10%

请以JSON数组格式输出，每条用例包含以下字段：
```json
[
  {{
    "case_number": "项目_模块_编号（格式如: BOOKSTORE_API_001）",
    "test_phase": "unit/integration/system/acceptance",
    "case_title": "预期结果（测试点）",
    "module": "所属项目或模块",
    "priority": "P0/P1/P2/P3/P4",
    "preconditions": "前置条件",
    "test_steps": "测试步骤",
    "test_data": "测试数据（没有可为空字符串）",
    "expected_result": "预期结果",
    "test_type": "http或local_python",
    "method": "GET/POST/PUT/DELETE等",
    "url": "API路径或函数路径",
    "expected_status": 200
  }}
]
```

只输出JSON数组，不要任何其他解释。确保JSON格式正确。"""

    return prompt


async def generate_structured_cases(
    request: TestCaseDesignRequest,
    source_code_map: dict[str, str],       # {file_id: source_code}
    source_analysis_map: dict[str, dict],   # {file_id: analysis}
    requirement_texts: list[str] = [],
    test_plan_text: str = "",
) -> TestCaseDesignResult:
    """生成结构化测试用例（非流式）"""
    all_cases: list[StructuredTestCase] = []
    rule_count = 0
    llm_count = 0
    thinking = ""

    # 1. 规则引擎生成（基于静态分析）
    if request.generate_rule:
        for file_id, analysis in source_analysis_map.items():
            source_code = source_code_map.get(file_id, "")
            filename = analysis.get("filename", file_id)
            functions = analysis.get("functions", [])
            classes = analysis.get("classes", [])
            apis = analysis.get("api_endpoints", [])
            language = analysis.get("language", "python")

            cnt = 0
            # 为每个函数生成单元测试
            for func in functions[:10]:
                func_name = func.get("name", "")
                case = StructuredTestCase(
                    id=str(uuid.uuid4()),
                    case_number=f"{filename.upper().replace('.','_')}_UNIT_{cnt+1:03d}",
                    test_phase=TestPhase.UNIT,
                    case_title=f"验证{func_name}函数功能正确性",
                    module=filename,
                    priority=Priority.P2,
                    preconditions=f"导入{filename}模块",
                    test_steps=f"1.调用{func_name}函数\\n2.验证返回值\\n3.验证边界条件",
                    test_data="",
                    expected_result=f"{func_name}函数按预期执行，返回正确结果",
                    test_type="local_python",
                    source="rule",
                )
                all_cases.append(case)
                cnt += 1

            # 为每个API端点生成集成测试
            for api in apis[:10]:
                api_path = api.get("path", api.get("route", ""))
                api_method = api.get("method", "GET")
                case = StructuredTestCase(
                    id=str(uuid.uuid4()),
                    case_number=f"{filename.upper().replace('.','_')}_INT_{cnt+1:03d}",
                    test_phase=TestPhase.INTEGRATION,
                    case_title=f"验证{api_method} {api_path}接口功能正确性",
                    module=filename,
                    priority=Priority.P1,
                    preconditions=f"服务已启动，{api_path}接口可用",
                    test_steps=f"1.构造{api_method}请求\\n2.发送请求到{api_path}\\n3.验证响应状态码\\n4.验证响应体内容",
                    test_data="",
                    expected_result=f"接口返回200状态码，响应体符合预期",
                    test_type="http",
                    method=api_method,
                    url=api_path,
                    expected_status=200,
                    source="rule",
                )
                all_cases.append(case)
                cnt += 1

            rule_count = len(all_cases)

    # 2. LLM 生成
    if request.generate_llm and source_code_map:
        system_prompt = "你是一位资深软件测试工程师，擅长编写高质量、全覆盖的测试用例。请用中文，只输出JSON。"

        # 取第一个源码文件作为主要分析对象
        first_file_id = list(source_code_map.keys())[0]
        source_code = source_code_map[first_file_id]
        analysis = source_analysis_map.get(first_file_id, {})
        filename = analysis.get("filename", "unknown")

        req_text = "\n\n".join(requirement_texts) if requirement_texts else ""

        prompt = _build_structured_prompt(
            source_code=source_code,
            filename=filename,
            analysis=analysis,
            requirement_text=req_text,
            test_plan_text=test_plan_text,
            constraints=request.constraints,
            total_count=max(20, request.total_count - rule_count),
        )

        try:
            result = await chat_async(prompt=prompt, system_prompt=system_prompt, temperature=0.4, max_tokens=8192)
            thinking = result[:500] if len(result) > 500 else result
            
            # 提取 JSON
            json_match = re.search(r'\[[\s\S]*\]', result, re.DOTALL)
            if json_match:
                cases_data = json.loads(json_match.group())
                for case_data in cases_data:
                    # 映射字段
                    phase_map = {
                        "unit": TestPhase.UNIT, "integration": TestPhase.INTEGRATION,
                        "system": TestPhase.SYSTEM, "acceptance": TestPhase.ACCEPTANCE,
                    }
                    priority_map = {
                        "P0": Priority.P0, "P1": Priority.P1, "P2": Priority.P2,
                        "P3": Priority.P3, "P4": Priority.P4,
                    }
                    case = StructuredTestCase(
                        id=str(uuid.uuid4()),
                        case_number=case_data.get("case_number", f"LLM_{llm_count+1:03d}"),
                        test_phase=phase_map.get(case_data.get("test_phase", "unit"), TestPhase.UNIT),
                        case_title=case_data.get("case_title", "未命名用例"),
                        module=case_data.get("module", filename),
                        priority=priority_map.get(case_data.get("priority", "P2"), Priority.P2),
                        preconditions=case_data.get("preconditions", ""),
                        test_steps=case_data.get("test_steps", ""),
                        test_data=case_data.get("test_data", ""),
                        expected_result=case_data.get("expected_result", ""),
                        test_type=case_data.get("test_type", "http"),
                        method=case_data.get("method", "GET"),
                        url=case_data.get("url", ""),
                        expected_status=case_data.get("expected_status", 200),
                        source="llm",
                    )
                    all_cases.append(case)
                    llm_count += 1
        except Exception as e:
            thinking = f"LLM生成异常: {e}"

    # 保存
    design_id = str(uuid.uuid4())
    save_design(design_id, all_cases)

    return TestCaseDesignResult(
        cases=all_cases,
        rule_count=rule_count,
        llm_count=llm_count,
        total=len(all_cases),
        thinking=thinking,
    )


async def generate_structured_cases_stream(
    request: TestCaseDesignRequest,
    source_code_map: dict[str, str],
    source_analysis_map: dict[str, dict],
    requirement_texts: list[str] = [],
    test_plan_text: str = "",
):
    """流式生成结构化测试用例（SSE）"""
    all_cases: list[StructuredTestCase] = []
    rule_count = 0
    llm_count = 0

    # 阶段1: 规则引擎
    yield {"event": "stage", "data": json.dumps({"stage": "rule", "message": "正在进行源码静态分析，规则引擎生成用例..."}, ensure_ascii=False)}
    
    if request.generate_rule:
        for file_id, analysis in source_analysis_map.items():
            source_code = source_code_map.get(file_id, "")
            filename = analysis.get("filename", file_id)
            functions = analysis.get("functions", [])
            apis = analysis.get("api_endpoints", [])
            
            for i, func in enumerate(functions[:10]):
                func_name = func.get("name", "")
                case = StructuredTestCase(
                    id=str(uuid.uuid4()),
                    case_number=f"{filename.upper().replace('.','_')}_UNIT_{i+1:03d}",
                    test_phase=TestPhase.UNIT,
                    case_title=f"验证{func_name}函数功能正确性",
                    module=filename,
                    priority=Priority.P2,
                    preconditions=f"导入{filename}模块",
                    test_steps=f"1.调用{func_name}函数\n2.验证返回值\n3.验证边界条件",
                    test_data="",
                    expected_result=f"{func_name}函数按预期执行，返回正确结果",
                    test_type="local_python",
                    source="rule",
                )
                all_cases.append(case)
            
            for i, api in enumerate(apis[:10]):
                api_path = api.get("path", api.get("route", ""))
                api_method = api.get("method", "GET")
                case = StructuredTestCase(
                    id=str(uuid.uuid4()),
                    case_number=f"{filename.upper().replace('.','_')}_INT_{i+1+len(functions[:10]):03d}",
                    test_phase=TestPhase.INTEGRATION,
                    case_title=f"验证{api_method} {api_path}接口功能正确性",
                    module=filename,
                    priority=Priority.P1,
                    preconditions=f"服务已启动，{api_path}接口可用",
                    test_steps=f"1.构造{api_method}请求\n2.发送请求到{api_path}\n3.验证响应状态码\n4.验证响应体内容",
                    test_data="",
                    expected_result=f"接口返回200状态码，响应体符合预期",
                    test_type="http",
                    method=api_method,
                    url=api_path,
                    expected_status=200,
                    source="rule",
                )
                all_cases.append(case)
        
        rule_count = len(all_cases)
        yield {"event": "stage", "data": json.dumps({"stage": "rule_done", "message": f"规则引擎生成完成: {rule_count}条用例", "rule_count": rule_count}, ensure_ascii=False)}

    # 阶段2: LLM生成
    if request.generate_llm and source_code_map:
        yield {"event": "stage", "data": json.dumps({"stage": "llm", "message": "正在调用LLM智能生成测试用例..."}, ensure_ascii=False)}
        
        first_file_id = list(source_code_map.keys())[0]
        source_code = source_code_map[first_file_id]
        analysis = source_analysis_map.get(first_file_id, {})
        filename = analysis.get("filename", "unknown")
        req_text = "\n\n".join(requirement_texts) if requirement_texts else ""
        
        system_prompt = "你是一位资深软件测试工程师，擅长编写高质量、全覆盖的测试用例。请用中文，只输出JSON。"
        prompt = _build_structured_prompt(
            source_code=source_code, filename=filename, analysis=analysis,
            requirement_text=req_text, test_plan_text=test_plan_text,
            constraints=request.constraints,
            total_count=max(20, request.total_count - rule_count),
        )
        
        full_content = ""
        try:
            async for chunk in chat_async_stream(prompt=prompt, system_prompt=system_prompt, temperature=0.4, max_tokens=8192):
                full_content += chunk
                yield {"event": "thinking_chunk", "data": json.dumps({"chunk": chunk}, ensure_ascii=False)}
            
            json_match = re.search(r'\[[\s\S]*\]', full_content, re.DOTALL)
            if json_match:
                cases_data = json.loads(json_match.group())
                phase_map = {
                    "unit": TestPhase.UNIT, "integration": TestPhase.INTEGRATION,
                    "system": TestPhase.SYSTEM, "acceptance": TestPhase.ACCEPTANCE,
                }
                priority_map = {
                    "P0": Priority.P0, "P1": Priority.P1, "P2": Priority.P2,
                    "P3": Priority.P3, "P4": Priority.P4,
                }
                for case_data in cases_data:
                    case = StructuredTestCase(
                        id=str(uuid.uuid4()),
                        case_number=case_data.get("case_number", f"LLM_{llm_count+1:03d}"),
                        test_phase=phase_map.get(case_data.get("test_phase", "unit"), TestPhase.UNIT),
                        case_title=case_data.get("case_title", "未命名用例"),
                        module=case_data.get("module", filename),
                        priority=priority_map.get(case_data.get("priority", "P2"), Priority.P2),
                        preconditions=case_data.get("preconditions", ""),
                        test_steps=case_data.get("test_steps", ""),
                        test_data=case_data.get("test_data", ""),
                        expected_result=case_data.get("expected_result", ""),
                        test_type=case_data.get("test_type", "http"),
                        method=case_data.get("method", "GET"),
                        url=case_data.get("url", ""),
                        expected_status=case_data.get("expected_status", 200),
                        source="llm",
                    )
                    all_cases.append(case)
                    llm_count += 1
        except Exception as e:
            yield {"event": "error", "data": json.dumps({"message": f"LLM生成异常: {e}"}, ensure_ascii=False)}

    # 保存
    design_id = str(uuid.uuid4())
    save_design(design_id, all_cases)
    
    result = TestCaseDesignResult(
        cases=all_cases, rule_count=rule_count,
        llm_count=llm_count, total=len(all_cases),
        thinking=full_content[:1000] if full_content else "",
    )
    yield {"event": "result", "data": json.dumps(result.model_dump(mode="json"), ensure_ascii=False)}
    yield {"event": "done", "data": json.dumps({"message": f"用例设计完成，共{len(all_cases)}条", "design_id": design_id}, ensure_ascii=False)}
