"""测试执行服务 — 分阶段（单元/集成/系统/验收）执行测试用例"""
from __future__ import annotations

import os
import json
import uuid
import asyncio
import time
import httpx
from datetime import datetime, timezone, timedelta

from app.models.schemas import (
    StructuredTestCase, TestPhase, TestStatus, TestExecutionRun,
    TestExecutionResult, TestExecutionLog, TestExecutionRequest,
)

EXECUTION_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "executions")
os.makedirs(EXECUTION_DIR, exist_ok=True)


def _get_tz():
    return timezone(timedelta(hours=8))


def save_execution_run(run: TestExecutionRun):
    """持久化执行运行"""
    filepath = os.path.join(EXECUTION_DIR, f"{run.id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(run.model_dump(mode="json"), f, ensure_ascii=False, indent=2)


def get_execution_run(run_id: str) -> TestExecutionRun | None:
    """获取执行运行"""
    filepath = os.path.join(EXECUTION_DIR, f"{run_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return TestExecutionRun(**data)


def list_execution_runs() -> list[TestExecutionRun]:
    """列出所有执行运行"""
    runs = []
    if not os.path.exists(EXECUTION_DIR):
        return runs
    for filename in os.listdir(EXECUTION_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(EXECUTION_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            runs.append(TestExecutionRun(**data))
    runs.sort(key=lambda r: r.started_at or datetime.min.replace(tzinfo=_get_tz()), reverse=True)
    return runs


async def execute_single_http_case(
    case: StructuredTestCase,
    target_url: str,
) -> TestExecutionResult:
    """执行单条HTTP测试用例"""
    start = time.time()
    url = f"{target_url.rstrip('/')}{case.url}" if case.url else target_url
    method = case.method.upper()
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            if method == "GET":
                resp = await client.get(url, headers=case.headers)
            elif method == "POST":
                resp = await client.post(url, json=case.body, headers=case.headers)
            elif method == "PUT":
                resp = await client.put(url, json=case.body, headers=case.headers)
            elif method == "DELETE":
                resp = await client.delete(url, headers=case.headers)
            else:
                resp = await client.request(method, url, json=case.body, headers=case.headers)
            
            duration = (time.time() - start) * 1000
            status = TestStatus.PASSED if resp.status_code == case.expected_status else TestStatus.FAILED
            
            return TestExecutionResult(
                case_id=case.id,
                case_number=case.case_number,
                case_title=case.case_title,
                test_phase=case.test_phase,
                status=status,
                duration_ms=round(duration, 2),
                actual_status=resp.status_code,
                actual_response=resp.text[:500],
                executed_at=datetime.now(_get_tz()),
            )
    except Exception as e:
        duration = (time.time() - start) * 1000
        return TestExecutionResult(
            case_id=case.id,
            case_number=case.case_number,
            case_title=case.case_title,
            test_phase=case.test_phase,
            status=TestStatus.ERROR,
            duration_ms=round(duration, 2),
            error_message=str(e),
            executed_at=datetime.now(_get_tz()),
        )


async def execute_local_python_case(case: StructuredTestCase) -> TestExecutionResult:
    """执行本地Python代码测试用例"""
    start = time.time()
    try:
        if not case.python_code:
            return TestExecutionResult(
                case_id=case.id,
                case_number=case.case_number,
                case_title=case.case_title,
                test_phase=case.test_phase,
                status=TestStatus.ERROR,
                duration_ms=0,
                error_message="无Python执行代码",
                executed_at=datetime.now(_get_tz()),
            )
        
        # 在一个受控的命名空间中执行
        namespace = {}
        exec(case.python_code, namespace)
        duration = (time.time() - start) * 1000
        
        return TestExecutionResult(
            case_id=case.id,
            case_number=case.case_number,
            case_title=case.case_title,
            test_phase=case.test_phase,
            status=TestStatus.PASSED,
            duration_ms=round(duration, 2),
            actual_response="本地Python代码执行成功",
            executed_at=datetime.now(_get_tz()),
        )
    except Exception as e:
        duration = (time.time() - start) * 1000
        return TestExecutionResult(
            case_id=case.id,
            case_number=case.case_number,
            case_title=case.case_title,
            test_phase=case.test_phase,
            status=TestStatus.FAILED,
            duration_ms=round(duration, 2),
            error_message=str(e),
            executed_at=datetime.now(_get_tz()),
        )


async def execute_phased_tests_stream(
    request: TestExecutionRequest,
    cases: list[StructuredTestCase],
):
    """分阶段流式执行测试用例"""
    run_id = str(uuid.uuid4())
    now = datetime.now(_get_tz())
    
    run = TestExecutionRun(
        id=run_id,
        status=TestStatus.RUNNING,
        started_at=now,
        current_phase=TestPhase.UNIT,
    )
    save_execution_run(run)
    
    phase_order = [
        TestPhase.UNIT,
        TestPhase.INTEGRATION,
        TestPhase.SYSTEM,
        TestPhase.ACCEPTANCE,
    ]
    
    # 按阶段分组
    phase_cases: dict[TestPhase, list[StructuredTestCase]] = {p: [] for p in phase_order}
    for case in cases:
        if case.test_phase in phase_cases:
            phase_cases[case.test_phase].append(case)
        else:
            phase_cases[TestPhase.UNIT].append(case)
    
    all_results: list[TestExecutionResult] = []
    all_logs: list[TestExecutionLog] = []
    
    for phase in phase_order:
        if phase not in request.phases:
            continue
        
        phase_case_list = phase_cases.get(phase, [])
        # 如果用户指定了特定case_ids，过滤
        if request.case_ids:
            phase_case_list = [c for c in phase_case_list if c.id in request.case_ids]
        
        if not phase_case_list:
            phase_msg = f"阶段 [{phase.value}] 无待执行用例，跳过"
            log = TestExecutionLog(
                phase=phase, case_id="", case_number="",
                case_title="", message=phase_msg, level="info",
            )
            all_logs.append(log)
            yield {"event": "log", "data": json.dumps(log.model_dump(mode="json"), ensure_ascii=False)}
            continue
        
        # 开始当前阶段
        phase_start_msg = f"========== 开始阶段: {phase.value} ({len(phase_case_list)}条用例) =========="
        log = TestExecutionLog(
            phase=phase, case_id="", case_number="",
            case_title="", message=phase_start_msg, level="info",
        )
        all_logs.append(log)
        yield {"event": "log", "data": json.dumps(log.model_dump(mode="json"), ensure_ascii=False)}
        
        # 更新运行状态
        run.current_phase = phase
        save_execution_run(run)
        
        yield {"event": "stage", "data": json.dumps({"stage": phase.value, "message": phase_start_msg}, ensure_ascii=False)}
        
        # 执行当前阶段所有用例
        for i, case in enumerate(phase_case_list):
            exec_log = TestExecutionLog(
                phase=phase,
                case_id=case.id,
                case_number=case.case_number,
                case_title=case.case_title,
                message=f"[{i+1}/{len(phase_case_list)}] 正在执行: {case.case_number} - {case.case_title}",
                level="info",
            )
            all_logs.append(exec_log)
            yield {"event": "log", "data": json.dumps(exec_log.model_dump(mode="json"), ensure_ascii=False)}
            
            # 执行用例
            if case.test_type == "local_python":
                result = await execute_local_python_case(case)
            else:
                result = await execute_http_case(case, request.target_url)
            
            all_results.append(result)
            yield {"event": "result", "data": json.dumps(result.model_dump(mode="json"), ensure_ascii=False)}
            
            # 结果日志
            emoji = "✅" if result.status == TestStatus.PASSED else ("❌" if result.status == TestStatus.FAILED else "⚠️")
            result_log = TestExecutionLog(
                phase=phase,
                case_id=case.id,
                case_number=case.case_number,
                case_title=case.case_title,
                message=f"{emoji} {result.status.value} | 耗时{result.duration_ms}ms" + (f" | {result.error_message[:100]}" if result.error_message else ""),
                level="success" if result.status == TestStatus.PASSED else ("error" if result.status == TestStatus.FAILED else "warning"),
            )
            all_logs.append(result_log)
            yield {"event": "log", "data": json.dumps(result_log.model_dump(mode="json"), ensure_ascii=False)}
            
            # 短暂延迟避免过于密集
            await asyncio.sleep(0.1)
        
        # 阶段完成
        phase_done_msg = f"========== 阶段 [{phase.value}] 执行完成 =========="
        log = TestExecutionLog(
            phase=phase, case_id="", case_number="",
            case_title="", message=phase_done_msg, level="success",
        )
        all_logs.append(log)
        yield {"event": "log", "data": json.dumps(log.model_dump(mode="json"), ensure_ascii=False)}
    
    # 汇总
    total = len(all_results)
    passed = sum(1 for r in all_results if r.status == TestStatus.PASSED)
    failed = sum(1 for r in all_results if r.status == TestStatus.FAILED)
    errors = sum(1 for r in all_results if r.status == TestStatus.ERROR)
    pass_rate = round(passed / total * 100, 2) if total > 0 else 0.0
    
    run.status = TestStatus.PASSED if pass_rate >= 90 else TestStatus.FAILED
    run.finished_at = datetime.now(_get_tz())
    run.total = total
    run.passed = passed
    run.failed = failed
    run.error = errors
    run.pass_rate = pass_rate
    run.results = all_results
    run.logs = all_logs
    run.phases_completed = [p for p in phase_order if p in request.phases and any(r.test_phase == p for r in all_results)]
    run.current_phase = None
    
    save_execution_run(run)
    
    summary_msg = f"测试执行完成！总计{total}条，通过{passed}，失败{failed}，错误{errors}，通过率{pass_rate}%"
    log = TestExecutionLog(
        phase=TestPhase.SYSTEM, case_id="", case_number="",
        case_title="", message=summary_msg, level="success" if pass_rate >= 90 else "warning",
    )
    all_logs.append(log)
    
    yield {"event": "summary", "data": json.dumps(run.model_dump(mode="json"), ensure_ascii=False)}
    yield {"event": "log", "data": json.dumps(log.model_dump(mode="json"), ensure_ascii=False)}
    yield {"event": "done", "data": json.dumps({"message": summary_msg, "run_id": run_id}, ensure_ascii=False)}


async def execute_http_case(case: StructuredTestCase, target_url: str) -> TestExecutionResult:
    """执行单条HTTP测试用例（导出函数）"""
    return await execute_single_http_case(case, target_url)


async def execute_local_case(case: StructuredTestCase) -> TestExecutionResult:
    """执行本地Python测试用例（导出函数）"""
    return await execute_local_python_case(case)
