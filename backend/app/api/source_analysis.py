"""源码分析 API — 基于 LangGraph Agent 流水线

提供以下功能:
- POST /api/source/upload       → 上传源码 → 触发 LangGraph Agent 分析
- GET  /api/source/             → 列出已上传源码
- GET  /api/source/analysis/{id} → 获取分析结果
- POST /api/source/generate-test-cases/{id} → 生成测试用例（规则+LLM）
- POST /api/source/run-tests/{id}              → 执行测试（本地Python / HTTP）
- POST /api/source/run-full-pipeline           → 一键运行完整 LangGraph QA 流水线
"""
import uuid
import json
import re
import asyncio
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse

from app.models.schemas import APIResponse, CodeAnalysisResult
from app.services.code_analyzer import (
    analyze_source_code,
    analyze_with_llm,
    save_source_code,
    list_source_codes,
)
from app.services.test_case_generator import (
    generate_test_cases_from_analysis,
    generate_test_cases_with_llm,
    to_test_case,
)
from app.services.test_runner import run_all_tests
from app.services.agent_pipeline import run_qa_pipeline, run_qa_pipeline_analysis_only

router = APIRouter(prefix="/api/source", tags=["源码分析 (LangGraph Agent)"])


@router.post("/upload")
async def upload_source_code(file: UploadFile = File(...)):
    """上传源代码文件 → 自动触发 LangGraph Agent 分析流水线"""
    content = await file.read()
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码的文本文件")

    file_id = str(uuid.uuid4())
    source_info = save_source_code(file_id, text, file.filename)

    # 自动分析（本地静态分析，不依赖外部 API）
    try:
        analysis = analyze_source_code(text, file.filename)
    except Exception as e:
        import traceback
        print(f"[upload_source_code] 静态分析异常: {e}\n{traceback.format_exc()}")
        analysis = CodeAnalysisResult(
            filename=file.filename,
            language="unknown",
            line_count=text.count('\n') + 1,
            description="静态分析失败",
            functions=[],
            classes=[],
            imports=[],
            api_endpoints=[],
            modules=[],
        )

    # LangChain LLM 深度分析（异步，可能超时，独立保护）
    try:
        llm_analysis = await analyze_with_llm(text, file.filename)
    except Exception as e:
        import traceback
        print(f"[upload_source_code] LLM 分析异常: {e}\n{traceback.format_exc()}")
        llm_analysis = {
            "software_position": "LLM 分析暂时不可用",
            "core_functions": [],
            "key_modules": [],
            "user_requirements": [],
            "potential_bugs": [],
            "test_suggestions": [],
        }

    return APIResponse(
        success=True,
        message=f"源码文件《{file.filename}》上传并分析成功",
        data={
            "source": source_info.model_dump(mode="json"),
            "analysis": analysis.model_dump(mode="json"),
            "llm_analysis": llm_analysis,
        },
    )


@router.post("/upload-and-run")
async def upload_and_run_full_pipeline(file: UploadFile = File(...)):
    """上传源码 → 一键运行完整 LangGraph QA Agent 流水线

    流水线阶段:
    1. 源码保存 + 静态分析
    2. LangChain LLM 深度分析
    3. 智能测试用例生成（规则+LLM双轨）
    4. 自动化测试执行
    5. LangChain LLM 报告生成

    返回完整的流水线执行结果
    """
    content = await file.read()
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件必须是 UTF-8 编码的文本文件")

    # 运行 LangGraph QA Agent 完整流水线
    try:
        result = await run_qa_pipeline(source_code=text, filename=file.filename)
    except Exception as e:
        import traceback
        raise HTTPException(status_code=500, detail=f"流水线执行失败: {str(e)}\n{traceback.format_exc()}")

    return APIResponse(
        success=True,
        message=f"LangGraph QA Agent 流水线执行完成: "
                f"通过率 {result.get('pass_rate', 0)}%, "
                f"生成 {result.get('test_case_count', 0)} 条测试用例",
        data={
            "file_id": result.get("file_id"),
            "filename": result.get("filename"),
            "current_stage": result.get("current_stage"),
            # 分析结果
            "analysis": result.get("analysis"),
            "llm_analysis": result.get("llm_analysis"),
            "thinking": result.get("thinking"),
            # 测试用例
            "test_cases": result.get("test_cases"),
            "rule_case_count": result.get("rule_case_count"),
            "llm_case_count": result.get("llm_case_count"),
            # 测试执行
            "test_run_id": result.get("test_run_id"),
            "pass_rate": result.get("pass_rate"),
            "total_tests": result.get("total_tests"),
            "passed_tests": result.get("passed_tests"),
            "failed_tests": result.get("failed_tests"),
            # 报告
            "report_id": result.get("report_id"),
            "ready_for_approval": result.get("ready_for_approval"),
            # 日志
            "messages": result.get("messages"),
            "errors": result.get("errors"),
        },
    )


@router.get("/analysis/{file_id}")
async def get_analysis(file_id: str):
    """获取源码分析结果"""
    sources = list_source_codes()
    source = next((s for s in sources if s.id == file_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="源码文件不存在")

    with open(source.filepath, "r", encoding="utf-8") as f:
        content = f.read()

    analysis = analyze_source_code(content, source.filename)
    llm_analysis = await analyze_with_llm(content, source.filename)

    return APIResponse(
        success=True,
        message="分析完成",
        data={
            "source": source.model_dump(mode="json"),
            "analysis": analysis.model_dump(mode="json"),
            "llm_analysis": llm_analysis,
        },
    )


@router.get("/")
async def list_sources():
    """获取所有已上传的源码文件"""
    sources = list_source_codes()
    return APIResponse(
        success=True,
        message=f"共 {len(sources)} 个源码文件",
        data={"sources": [s.model_dump(mode="json") for s in sources]},
    )


@router.post("/generate-test-cases/{file_id}")
async def create_test_cases(file_id: str, use_llm: bool = True):
    """基于源码分析生成测试用例（规则引擎 + LangChain LLM 双轨制）"""
    sources = list_source_codes()
    source = next((s for s in sources if s.id == file_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="源码文件不存在")

    with open(source.filepath, "r", encoding="utf-8") as f:
        content = f.read()

    analysis = analyze_source_code(content, source.filename)

    # 规则生成（传递源码路径以支持 local_python 测试）
    rule_cases = generate_test_cases_from_analysis(analysis, source.filepath)

    # LangChain LLM 智能生成（同时返回思考过程）
    llm_cases = []
    thinking = ""
    if use_llm:
        llm_result = await generate_test_cases_with_llm(content, source.filename, analysis)
        llm_cases = llm_result.get("cases", [])
        thinking = llm_result.get("thinking", "")

    all_cases = rule_cases + llm_cases

    return APIResponse(
        success=True,
        message=f"成功生成 {len(all_cases)} 条测试用例（规则{len(rule_cases)}条 + LangChain LLM{len(llm_cases)}条）",
        data={
            "cases": [c.model_dump(mode="json") for c in all_cases],
            "rule_count": len(rule_cases),
            "llm_count": len(llm_cases),
            "thinking": thinking,
        },
    )


def _sse_event(event: str, data: dict) -> str:
    """构建 SSE 格式的事件字符串"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _extract_json_array(text: str) -> list:
    """从文本中鲁棒地提取 JSON 数组/对象列表。支持 LLM 输出中常见的格式瑕疵（缺失逗号、多余注释、代码块残留等）。"""
    # 1. 尝试直接解析整个文本
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parsed
        elif isinstance(parsed, dict):
            return [parsed]
    except Exception:
        pass

    # 2. 尝试定位最外层 [...] 并解析
    start = text.find('[')
    end = text.rfind(']')
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass

    # 3. 逐字符扫描提取每个顶层 { ... } 对象（支持嵌套）
    objects = []
    depth = 0
    obj_start = -1
    in_string = False
    escape = False

    for i, ch in enumerate(text):
        if escape:
            escape = False
            continue
        if ch == '\\':
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == '{':
            if depth == 0:
                obj_start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and obj_start != -1:
                try:
                    obj = json.loads(text[obj_start:i + 1])
                    if isinstance(obj, dict):
                        objects.append(obj)
                except Exception:
                    pass
                obj_start = -1

    return objects


@router.post("/generate-test-cases-stream/{file_id}")
async def create_test_cases_stream(
    file_id: str,
    unit_count: int = Query(0, description="单元测试用例数量，0表示不限"),
    boundary_count: int = Query(0, description="边界测试用例数量，0表示不限"),
    integration_count: int = Query(0, description="集成测试用例数量，0表示不限"),
    security_count: int = Query(0, description="安全测试用例数量，0表示不限"),
    total_count: int = Query(0, description="总用例数量，0表示不限"),
):
    """SSE 流式生成测试用例 — 实时推送 Agent 思考过程"""
    from app.services.llm_service import chat_async_stream

    sources = list_source_codes()
    source = next((s for s in sources if s.id == file_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="源码文件不存在")

    with open(source.filepath, "r", encoding="utf-8") as f:
        content = f.read()

    analysis = analyze_source_code(content, source.filename)

    # 规则引擎先行生成
    rule_cases = generate_test_cases_from_analysis(analysis, source.filepath)

    # 构建 LLM prompt
    coverage_lines = []
    if unit_count > 0:
        coverage_lines.append(f"1. 单元测试: {unit_count} 条（正常输入、异常输入、空值处理）")
    else:
        coverage_lines.append("1. 单元测试（正常输入、异常输入、空值处理）")
    if boundary_count > 0:
        coverage_lines.append(f"2. 边界测试: {boundary_count} 条（最大值、最小值、超长字符串、特殊字符）")
    else:
        coverage_lines.append("2. 边界测试（最大值、最小值、超长字符串、特殊字符）")
    if integration_count > 0:
        coverage_lines.append(f"3. 集成测试: {integration_count} 条（完整接口调用流程）")
    else:
        coverage_lines.append("3. 集成测试（完整接口调用流程）")
    if security_count > 0:
        coverage_lines.append(f"4. 安全测试: {security_count} 条（SQL注入、XSS、未授权访问）")
    else:
        coverage_lines.append("4. 安全测试（SQL注入、XSS、未授权访问）")
    total_hint = f"总共生成约 {total_count} 条测试用例。" if total_count > 0 else ""

    prompt = f"""请根据以下源代码分析结果，生成结构化测试用例：

文件名: {source.filename}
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
{chr(10).join(coverage_lines)}
{total_hint}
请确保输出格式严格符合上述 <thinking> 和 <test_cases> 标签要求。"""

    async def event_generator():
        # Step 1: 分析阶段
        yield _sse_event("stage", {
            "stage": "analyzing",
            "message": f"🔍 静态分析完成: 识别到 {len(analysis.functions or [])} 个函数, {len(analysis.api_endpoints or [])} 个API端点",
            "rule_count": len(rule_cases),
        })
        await asyncio.sleep(0.3)

        # Step 2: LLM 调用阶段
        yield _sse_event("stage", {
            "stage": "llm_calling",
            "message": "✨ 正在调用 DeepSeek LLM, 请耐心等待模型响应...",
        })
        await asyncio.sleep(0.2)

        # Step 3: 流式接收 LLM 思考过程
        yield _sse_event("stage", {
            "stage": "streaming",
            "message": "📡 实时接收 Agent 思考过程中...",
        })

        full_response = ""
        try:
            async for chunk in chat_async_stream(
                prompt=prompt,
                system_prompt="你是一个资深软件测试工程师，擅长设计全面的测试用例。请用中文回答。case_type 只能使用以下枚举值之一：unit（单元测试）、boundary（边界测试）、integration（集成测试）、performance（性能测试）、security（安全测试）。禁止使用其他值如 edge、api、functional 等。",
                temperature=0.3,
                max_tokens=4096,
            ):
                full_response += chunk
                yield _sse_event("thinking_chunk", {"chunk": chunk})
        except Exception as e:
            yield _sse_event("error", {"message": f"LLM 调用失败: {str(e)}"})
            # fallback: 仅返回规则引擎结果
            all_cases = [c.model_dump(mode="json") for c in rule_cases]
            yield _sse_event("result", {
                "thinking": f"⚠️ LLM 调用失败: {str(e)}\n已使用规则引擎生成 {len(all_cases)} 条基础用例。",
                "cases": all_cases,
                "rule_count": len(rule_cases),
                "llm_count": 0,
            })
            yield _sse_event("done", {"message": "生成完成（仅规则引擎）"})
            return

        # Step 4: 解析 LLM 完整响应
        yield _sse_event("stage", {
            "stage": "parsing",
            "message": "📝 正在解析测试用例结构...",
        })
        await asyncio.sleep(0.2)

        # 提取 thinking
        thinking = ""
        thinking_match = re.search(r'<thinking>(.*?)</thinking>', full_response, re.DOTALL)
        if thinking_match:
            thinking = thinking_match.group(1).strip()

        # 提取 test_cases
        llm_cases = []
        cases_match = re.search(r'<test_cases>(.*?)</test_cases>', full_response, re.DOTALL)
        if cases_match:
            json_str = cases_match.group(1).strip()
        else:
            json_str = full_response.strip()

        # 统一处理 markdown 代码块标记（无论匹配到标签与否）
        if json_str.startswith("```json"):
            json_str = json_str[7:]
        if json_str.startswith("```"):
            json_str = json_str[3:]
        if json_str.endswith("```"):
            json_str = json_str[:-3]
        json_str = json_str.strip()

        parse_error = None
        test_cases_data = _extract_json_array(json_str)
        if not test_cases_data and json_str:
            parse_error = "无法从 LLM 响应中提取有效的测试用例 JSON"

        if parse_error and json_str:
            yield _sse_event("error", {"message": f"解析测试用例 JSON 失败: {parse_error}"})
            thinking = (thinking + f"\n\n⚠️ 解析失败: {parse_error}") if thinking else f"⚠️ 解析失败: {parse_error}"

        # 将解析结果转换为 GeneratedTestCase 对象
        try:
            from app.models.schemas import TestCaseType, GeneratedTestCase
            case_type_map = {
                "edge": TestCaseType.BOUNDARY, "boundary": TestCaseType.BOUNDARY,
                "unit": TestCaseType.UNIT, "integration": TestCaseType.INTEGRATION,
                "performance": TestCaseType.PERFORMANCE, "security": TestCaseType.SECURITY,
            }
            for tc in test_cases_data:
                if not isinstance(tc, dict):
                    continue
                raw_type = tc.get("case_type", "unit")
                if isinstance(raw_type, TestCaseType):
                    ct = raw_type
                else:
                    ct = case_type_map.get(str(raw_type).lower().strip(), TestCaseType.UNIT)
                llm_cases.append(GeneratedTestCase(
                    id=tc.get("id", f"LLM-{uuid.uuid4().hex[:8]}"),
                    name=tc.get("name", "未命名用例"),
                    description=tc.get("description", ""),
                    case_type=ct,
                    test_type=tc.get("test_type", "http"),
                    method=tc.get("method", "GET"),
                    url=tc.get("url", "/"),
                    body=tc.get("body"),
                    expected_status=tc.get("expected_status", 200),
                    expected_response_contains=tc.get("expected_response_contains"),
                ))
        except Exception as e:
            if json_str:
                yield _sse_event("error", {"message": f"处理测试用例结构失败: {str(e)}"})
                thinking = (thinking + f"\n\n⚠️ 处理失败: {str(e)}") if thinking else f"⚠️ 处理失败: {str(e)}"

        # Step 5: 返回最终结果
        all_cases = [c.model_dump(mode="json") for c in rule_cases] + [c.model_dump(mode="json") for c in llm_cases]
        yield _sse_event("result", {
            "thinking": thinking,
            "cases": all_cases,
            "rule_count": len(rule_cases),
            "llm_count": len(llm_cases),
            "total": len(all_cases),
        })
        yield _sse_event("done", {
            "message": f"生成完成: 共 {len(all_cases)} 条用例 (规则{len(rule_cases)} + LLM{len(llm_cases)})",
        })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/run-tests/{file_id}")
async def run_source_tests(file_id: str, target_url: str = "http://localhost:8000"):
    """基于源码生成的测试用例执行测试"""
    sources = list_source_codes()
    source = next((s for s in sources if s.id == file_id), None)
    if not source:
        raise HTTPException(status_code=404, detail="源码文件不存在")

    with open(source.filepath, "r", encoding="utf-8") as f:
        content = f.read()

    analysis = analyze_source_code(content, source.filename)
    cases = generate_test_cases_from_analysis(analysis, source.filepath)

    # 转换为可执行的TestCase
    test_cases = [to_test_case(c) for c in cases]

    # 执行测试
    test_run = await run_all_tests(base_url=target_url, test_cases=test_cases)

    from app.services.report_generator import generate_report
    report = generate_report(test_run)

    return APIResponse(
        success=True,
        message=f"源码测试执行完成，通过率 {test_run.pass_rate}%",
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
