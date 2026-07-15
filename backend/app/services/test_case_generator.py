import json
import os
import re
import uuid
from datetime import datetime, timezone, timedelta

from app.models.schemas import (
    TestCase,
    TestCaseType,
    GeneratedTestCase,
    CodeAnalysisResult,
    TestStatus,
)
from app.services.llm_service import chat_async


BUILTIN_TEST_CASES: list[dict] = []


def _build_example_args(args_str: str) -> str:
    """根据参数签名构造示例调用参数"""
    if not args_str:
        return ""

    parts = [p.strip() for p in args_str.split(",") if p.strip()]
    values = []

    for part in parts:
        # 去掉类型注解
        if ":" in part:
            part = part.split(":")[0].strip()
        # 去掉默认值
        if "=" in part:
            part = part.split("=")[0].strip()

        name = part.strip()
        if not name or name == "self":
            continue

        # 启发式参数值
        if "guess" in name.lower() or "num" in name.lower() or "count" in name.lower():
            values.append("50")
        elif "id" in name.lower():
            values.append('"test_001"')
        elif "name" in name.lower():
            values.append('"test_name"')
        elif "email" in name.lower():
            values.append('"test@example.com"')
        elif "url" in name.lower() or "path" in name.lower():
            values.append('"/test"')
        else:
            values.append('"test_value"')

    return ", ".join(values)


def _guess_class_name(source_path: str, func_line: int) -> str | None:
    """从源码中猜测函数所属的类名"""
    try:
        with open(source_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        target_line = func_line - 1
        for i in range(target_line, -1, -1):
            line = lines[i] if i < len(lines) else ""
            match = re.match(r'^class\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\([^)]*\))?:', line)
            if match:
                return match.group(1)
    except Exception:
        pass
    return None


def _generate_local_python_cases(source_path: str, func: dict) -> list[GeneratedTestCase]:
    """为纯Python函数生成本地执行测试用例"""
    func_name = func.get("name", "")
    args = func.get("args", "").strip()
    func_line = func.get("line", 0)
    module_name = os.path.splitext(os.path.basename(source_path))[0]
    source_path = os.path.normpath(os.path.abspath(source_path))
    source_dir = os.path.dirname(source_path)

    # 跳过需要用户交互的函数
    if func_name in ("play_cli", "main", "run", "start"):
        return []

    # 判断是否是类方法
    is_method = args.startswith("self")
    class_name = _guess_class_name(source_path, func_line) if is_method else None

    # 构建调用参数
    real_args = args
    if is_method:
        real_args = args.split(",", 1)[1].strip() if "," in args else ""

    arg_values = _build_example_args(real_args)

    # 构建测试代码
    if is_method and class_name:
        setup = f"obj = module.{class_name}()"
        call = f"result = obj.{func_name}({arg_values})"
    else:
        setup = ""
        call = f"result = module.{func_name}({arg_values})"

    # 返回 None 的方法需要特殊处理
    none_returning = ("__init__", "restart", "close", "shutdown", "cleanup")
    assertion = "assert result is not None" if func_name not in none_returning else "# returns None, just verify no exception"

    normal_code = f'''import sys, os, json, traceback
sys.path.insert(0, {repr(source_dir)})

import importlib.util
spec = importlib.util.spec_from_file_location({repr(module_name)}, {repr(source_path)})
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

{setup}
try:
    {call}
    {assertion}
    print(json.dumps({{"status": "PASS", "result": str(result)}}))
except Exception as e:
    print(json.dumps({{"status": "FAIL", "message": str(e), "trace": traceback.format_exc()}}))
    sys.exit(1)
'''

    cases = [GeneratedTestCase(
        id=f"PY-{uuid.uuid4().hex[:8]}",
        name=f"单元测试: {func_name} 正常调用",
        description=f"本地执行测试函数 {func_name}({real_args})",
        case_type=TestCaseType.UNIT,
        test_type="local_python",
        method="GET",
        url=f"/local/{func_name}",
        expected_status=200,
        source_function=func_name,
        python_code=normal_code,
    )]

    # 如果有参数，生成空参数/异常参数测试
    if real_args and not is_method:
        empty_call = f"result = module.{func_name}()"
        empty_code = f'''import sys, os, json, traceback
sys.path.insert(0, {repr(source_dir)})
import importlib.util
spec = importlib.util.spec_from_file_location({repr(module_name)}, {repr(source_path)})
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
try:
    {empty_call}
    print(json.dumps({{"status": "PASS", "message": "无参数调用成功"}}))
except TypeError as e:
    print(json.dumps({{"status": "PASS", "message": "预期内的参数错误: " + str(e)}}))
except Exception as e:
    print(json.dumps({{"status": "FAIL", "message": str(e), "trace": traceback.format_exc()}}))
    sys.exit(1)
'''
        cases.append(GeneratedTestCase(
            id=f"PY-{uuid.uuid4().hex[:8]}",
            name=f"单元测试: {func_name} 空参数",
            description=f"测试函数 {func_name} 使用空参数",
            case_type=TestCaseType.BOUNDARY,
            test_type="local_python",
            method="GET",
            url=f"/local/{func_name}",
            expected_status=200,
            source_function=func_name,
            python_code=empty_code,
        ))

    return cases


def _generate_boundary_cases_for_api(endpoint: dict, source_functions: list[dict]) -> list[GeneratedTestCase]:
    """为API端点生成边界测试用例"""
    cases = []
    method = endpoint.get("method", "GET")
    path = endpoint.get("path", "")
    
    # 边界测试：空路径参数
    if "{" in path:
        cases.append(GeneratedTestCase(
            id=f"BC-{uuid.uuid4().hex[:8]}",
            name=f"边界测试: 空路径参数 {path}",
            description=f"测试 {method} {path} 使用空或无效路径参数",
            case_type=TestCaseType.BOUNDARY,
            method=method,
            url=path.replace("{", "").replace("}", "").replace("//", "/"),
            expected_status=404,
        ))
    
    # 边界测试：超长输入
    if method in ["POST", "PUT"]:
        cases.append(GeneratedTestCase(
            id=f"BC-{uuid.uuid4().hex[:8]}",
            name=f"边界测试: 超长字段 {path}",
            description=f"测试 {method} {path} 使用超长字符串字段",
            case_type=TestCaseType.BOUNDARY,
            method=method,
            url=path,
            body={"name": "x" * 1000, "email": "test@example.com"},
            expected_status=422,
        ))
    
    # 边界测试：缺少必填字段
    if method in ["POST", "PUT"]:
        cases.append(GeneratedTestCase(
            id=f"BC-{uuid.uuid4().hex[:8]}",
            name=f"边界测试: 缺少必填字段 {path}",
            description=f"测试 {method} {path} 不发送必填字段",
            case_type=TestCaseType.BOUNDARY,
            method=method,
            url=path,
            body={},
            expected_status=422,
        ))
    
    # 边界测试：特殊字符/XSS
    if method in ["POST", "PUT"]:
        cases.append(GeneratedTestCase(
            id=f"BC-{uuid.uuid4().hex[:8]}",
            name=f"边界测试: 特殊字符注入 {path}",
            description=f"测试 {method} {path} 使用特殊字符和潜在XSS payload",
            case_type=TestCaseType.BOUNDARY,
            method=method,
            url=path,
            body={"name": "<script>alert(1)</script>", "email": "test@example.com"},
            expected_status=422,
        ))
    
    # 边界测试：非法方法
    cases.append(GeneratedTestCase(
        id=f"BC-{uuid.uuid4().hex[:8]}",
        name=f"边界测试: 非法HTTP方法 {path}",
        description=f"测试对 {path} 使用不支持的HTTP方法",
        case_type=TestCaseType.BOUNDARY,
        method="PATCH" if method != "PATCH" else "TRACE",
        url=path,
        expected_status=405,
    ))
    
    return cases


def _generate_unit_cases_for_function(func: dict, has_api_endpoints: bool = True) -> list[GeneratedTestCase]:
    """为函数生成单元测试用例"""
    cases = []
    func_name = func.get("name", "")
    args = func.get("args", "")

    if has_api_endpoints:
        # 基础单元测试：正常调用（HTTP方式）
        cases.append(GeneratedTestCase(
            id=f"UT-{uuid.uuid4().hex[:8]}",
            name=f"单元测试: {func_name} 正常调用",
            description=f"测试函数 {func_name}({args}) 的正常执行路径",
            case_type=TestCaseType.UNIT,
            test_type="http",
            method="GET",
            url=f"/api/test/{func_name}",
            expected_status=200,
            source_function=func_name,
        ))

        # 单元测试：空参数
        if args and args != "self":
            cases.append(GeneratedTestCase(
                id=f"UT-{uuid.uuid4().hex[:8]}",
                name=f"单元测试: {func_name} 空参数",
                description=f"测试函数 {func_name} 使用空/None参数",
                case_type=TestCaseType.UNIT,
                test_type="http",
                method="GET",
                url=f"/api/test/{func_name}",
                expected_status=400,
                source_function=func_name,
            ))

    return cases


def generate_test_cases_from_analysis(analysis: CodeAnalysisResult, source_path: str = "") -> list[GeneratedTestCase]:
    """基于源码分析结果自动生成测试用例"""
    cases = []
    has_api = bool(analysis.api_endpoints)
    is_python = analysis.language == "python"

    # 1. 为API端点生成测试用例
    if analysis.api_endpoints:
        for endpoint in analysis.api_endpoints:
            # 基础功能测试
            cases.append(GeneratedTestCase(
                id=f"IT-{uuid.uuid4().hex[:8]}",
                name=f"接口测试: {endpoint.get('method', 'GET')} {endpoint.get('path', '')}",
                description=f"测试 {endpoint.get('framework', 'unknown')} 框架的 {endpoint.get('path', '')} 端点",
                case_type=TestCaseType.INTEGRATION,
                test_type="http",
                method=endpoint.get("method", "GET"),
                url=endpoint.get("path", "/"),
                expected_status=200 if endpoint.get("method") == "GET" else 201,
            ))

            # 边界测试
            cases.extend(_generate_boundary_cases_for_api(endpoint, analysis.functions or []))

    # 2. 为函数生成单元测试
    if analysis.functions:
        if has_api or not source_path or not is_python:
            # 有API时生成HTTP测试，或非Python文件
            for func in analysis.functions:
                cases.extend(_generate_unit_cases_for_function(func, has_api_endpoints=has_api))
        else:
            # 无API的纯Python模块，生成本地Python测试
            for func in analysis.functions:
                cases.extend(_generate_local_python_cases(source_path, func))

    # 3. 如果没有API和函数，生成通用测试用例
    if not cases:
        cases.append(GeneratedTestCase(
            id=f"GT-{uuid.uuid4().hex[:8]}",
            name=f"通用测试: {analysis.filename} 基础功能",
            description=f"对 {analysis.filename} 进行基础功能验证",
            case_type=TestCaseType.UNIT,
            test_type="http",
            method="GET",
            url="/api/health",
            expected_status=200,
        ))

    return cases


async def generate_test_cases_with_llm(source_code: str, filename: str, analysis: CodeAnalysisResult) -> dict:
    """使用LLM生成更智能的测试用例，同时返回思考过程"""
    prompt = f"""请根据以下源代码分析结果，生成结构化测试用例：

文件名: {filename}
语言: {analysis.language}
描述: {analysis.description}

函数列表:
{json.dumps(analysis.functions or [], ensure_ascii=False, indent=2)}

API端点:
{json.dumps(analysis.api_endpoints or [], ensure_ascii=False, indent=2)}

请按以下格式输出：

<thinking>
请在这里展示你的思考过程：
1. 分析源码的主要功能和架构
2. 识别关键测试点（正常路径、边界条件、异常处理）
3. 说明为什么设计这些测试用例
4. 对潜在风险的评估
</thinking>

<test_cases>
[
  {{
    "id": "test_001",
    "name": "测试名称",
    "description": "测试描述",
    "case_type": "unit",
    "method": "GET",
    "url": "/api/path",
    "body": {{}},
    "expected_status": 200,
    "expected_response_contains": "success"
  }}
]
</test_cases>

要求覆盖：
1. 单元测试（正常输入、异常输入、空值处理）
2. 边界测试（最大值、最小值、超长字符串、特殊字符）
3. 集成测试（完整接口调用流程）
4. 安全测试（SQL注入、XSS、未授权访问）
"""

    try:
        response = await chat_async(
            prompt=prompt,
            system_prompt="你是一个资深软件测试工程师，擅长设计全面的测试用例。请用中文回答。case_type 只能使用以下枚举值之一：unit（单元测试）、boundary（边界测试）、integration（集成测试）、performance（性能测试）、security（安全测试）。禁止使用其他值如 edge、api、functional 等。",
            temperature=0.3
        )

        # 提取 thinking
        thinking = ""
        thinking_match = re.search(r'<thinking>(.*?)</thinking>', response, re.DOTALL)
        if thinking_match:
            thinking = thinking_match.group(1).strip()

        # 提取 test_cases
        cases_match = re.search(r'<test_cases>(.*?)</test_cases>', response, re.DOTALL)
        if cases_match:
            json_str = cases_match.group(1).strip()
        else:
            json_str = response.strip()

        # 统一处理 markdown 代码块标记（无论匹配到标签与否）
        if json_str.startswith("```json"):
            json_str = json_str[7:]
        if json_str.startswith("```"):
            json_str = json_str[3:]
        if json_str.endswith("```"):
            json_str = json_str[:-3]
        json_str = json_str.strip()

        # 解析 JSON 数组，失败时尝试从文本中提取 [...]
        if not json_str:
            test_cases_data = []
        else:
            try:
                test_cases_data = json.loads(json_str)
            except Exception:
                start = json_str.find('[')
                end = json_str.rfind(']')
                if start != -1 and end != -1 and end > start:
                    try:
                        test_cases_data = json.loads(json_str[start:end+1])
                    except Exception:
                        test_cases_data = []
                else:
                    test_cases_data = []
        cases = []
        # LLM 可能生成非标准 case_type，做容错映射
        case_type_map = {
            "edge": TestCaseType.BOUNDARY,
            "boundary": TestCaseType.BOUNDARY,
            "unit": TestCaseType.UNIT,
            "integration": TestCaseType.INTEGRATION,
            "performance": TestCaseType.PERFORMANCE,
            "security": TestCaseType.SECURITY,
        }
        for tc in test_cases_data:
            raw_type = tc.get("case_type", "unit")
            if isinstance(raw_type, TestCaseType):
                case_type = raw_type
            else:
                case_type = case_type_map.get(str(raw_type).lower().strip(), TestCaseType.UNIT)
            cases.append(GeneratedTestCase(
                id=tc.get("id", f"LLM-{uuid.uuid4().hex[:8]}"),
                name=tc.get("name", "未命名用例"),
                description=tc.get("description", ""),
                case_type=case_type,
                test_type=tc.get("test_type", "http"),
                method=tc.get("method", "GET"),
                url=tc.get("url", "/"),
                body=tc.get("body"),
                expected_status=tc.get("expected_status", 200),
                expected_response_contains=tc.get("expected_response_contains"),
            ))
        return {"thinking": thinking, "cases": cases}
    except Exception as e:
        print(f"LLM生成测试用例失败: {e}")
        return {"thinking": f"LLM生成失败: {e}", "cases": []}



def to_test_case(generated: GeneratedTestCase) -> TestCase:
    """将GeneratedTestCase转换为可执行的TestCase"""
    return TestCase(
        id=generated.id,
        name=generated.name,
        description=generated.description,
        test_type=generated.test_type,
        method=generated.method,
        url=generated.url,
        headers=generated.headers,
        body=generated.body,
        expected_status=generated.expected_status,
        expected_response_contains=generated.expected_response_contains,
        python_code=generated.python_code,
    )