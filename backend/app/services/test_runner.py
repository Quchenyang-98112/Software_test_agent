"""测试执行服务 — 执行接口自动化测试并收集结果"""
import asyncio
import os
import sys
import tempfile
import time
import traceback
import uuid
from datetime import datetime, timezone, timedelta

import httpx

from app.models.schemas import (
    TestCase,
    TestResult,
    TestRun,
    TestStatus,
    PipelineStage,
)
from app.data.test_cases import SAMPLE_TEST_CASES

# 全局存储
_test_runs: dict[str, TestRun] = {}
_current_stage: PipelineStage = PipelineStage.AUDIT


def get_current_stage() -> PipelineStage:
    return _current_stage


def set_current_stage(stage: PipelineStage):
    global _current_stage
    _current_stage = stage


def get_test_run(run_id: str) -> TestRun | None:
    return _test_runs.get(run_id)


def get_all_test_runs() -> list[TestRun]:
    return list(_test_runs.values())


async def execute_python_test(tc: TestCase) -> TestResult:
    """执行本地Python测试用例"""
    import subprocess

    start = time.perf_counter()
    result = TestResult(
        test_case_id=tc.id,
        test_case_name=tc.name,
        status=TestStatus.PENDING,
        executed_at=datetime.now(timezone(timedelta(hours=8))),
    )

    if not tc.python_code:
        result.status = TestStatus.ERROR
        result.error_message = "Python测试代码为空"
        return result

    # 写入临时文件
    temp_path = ""
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write(tc.python_code)
            temp_path = f.name

        # 使用同步subprocess（通过线程池）避免Windows上asyncio子进程的问题
        def _run():
            return subprocess.run(
                [sys.executable, temp_path],
                capture_output=True,
                text=True,
                timeout=tc.timeout if tc.timeout else 30,
                encoding='utf-8',
                errors='replace',
            )

        proc = await asyncio.to_thread(_run)
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        stdout_text = proc.stdout or ""
        stderr_text = proc.stderr or ""
        result.actual_response = stdout_text[:2000]

        if proc.returncode == 0:
            result.status = TestStatus.PASSED
            result.actual_status = 200
        else:
            result.status = TestStatus.FAILED
            result.actual_status = 500
            result.error_message = stderr_text[:500] or stdout_text[:500] or f"Python代码执行失败 (exit={proc.returncode})"

    except subprocess.TimeoutExpired:
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.status = TestStatus.ERROR
        result.error_message = f"执行超时 ({tc.timeout}s)"
        result.error_trace = traceback.format_exc()

    except Exception as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.status = TestStatus.ERROR
        result.error_message = f"执行错误: {str(e)}"
        result.error_trace = traceback.format_exc()

    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except Exception:
                pass

    return result


async def execute_single_test(tc: TestCase, base_url: str, client: httpx.AsyncClient | None = None) -> TestResult:
    """执行单个测试用例"""
    # 本地Python测试
    if tc.test_type == "local_python":
        return await execute_python_test(tc)

    # HTTP测试需要客户端
    if client is None:
        result = TestResult(
            test_case_id=tc.id,
            test_case_name=tc.name,
            status=TestStatus.ERROR,
            executed_at=datetime.now(timezone(timedelta(hours=8))),
        )
        result.error_message = "HTTP测试未提供客户端"
        return result

    start = time.perf_counter()
    result = TestResult(
        test_case_id=tc.id,
        test_case_name=tc.name,
        status=TestStatus.PENDING,
        executed_at=datetime.now(timezone(timedelta(hours=8))),
    )

    try:
        response = await client.request(
            method=tc.method,
            url=base_url.rstrip("/") + "/" + tc.url.lstrip("/"),
            headers=tc.headers,
            json=tc.body,
            timeout=tc.timeout,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.actual_status = response.status_code
        result.actual_response = response.text[:2000]

        # 判断测试结果
        if response.status_code == tc.expected_status:
            if tc.expected_response_contains:
                if tc.expected_response_contains.lower() in response.text.lower():
                    result.status = TestStatus.PASSED
                else:
                    result.status = TestStatus.FAILED
                    result.error_message = (
                        f"响应体中未找到期望内容 '{tc.expected_response_contains}'"
                    )
            else:
                result.status = TestStatus.PASSED
        else:
            result.status = TestStatus.FAILED
            result.error_message = (
                f"期望状态码 {tc.expected_status}, 实际 {response.status_code}"
            )

    except httpx.TimeoutException:
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.status = TestStatus.ERROR
        result.error_message = f"请求超时 ({tc.timeout}s)"
        result.error_trace = traceback.format_exc()

    except httpx.ConnectError as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.status = TestStatus.ERROR
        result.error_message = f"连接失败: {str(e)}"
        result.error_trace = traceback.format_exc()

    except Exception as e:
        elapsed_ms = (time.perf_counter() - start) * 1000
        result.duration_ms = round(elapsed_ms, 2)
        result.status = TestStatus.ERROR
        result.error_message = f"未知错误: {str(e)}"
        result.error_trace = traceback.format_exc()

    return result


async def run_all_tests(
    base_url: str = "http://localhost:8000",
    test_cases: list[TestCase] | None = None,
) -> TestRun:
    """运行所有测试用例并生成 TestRun"""
    global _current_stage
    _current_stage = PipelineStage.TESTING

    if test_cases is None:
        test_cases = SAMPLE_TEST_CASES

    run_id = str(uuid.uuid4())
    tz = timezone(timedelta(hours=8))

    test_run = TestRun(
        id=run_id,
        name=f"TestRun-{datetime.now(tz).strftime('%Y%m%d-%H%M%S')}",
        status=TestStatus.RUNNING,
        started_at=datetime.now(tz),
        total=len(test_cases),
    )
    _test_runs[run_id] = test_run

    # 执行所有测试
    async with httpx.AsyncClient(verify=False) as client:
        async def run_one(tc: TestCase) -> TestResult:
            if tc.test_type == "local_python":
                return await execute_single_test(tc, base_url)
            return await execute_single_test(tc, base_url, client)

        tasks = [run_one(tc) for tc in test_cases]
        results = await asyncio.gather(*tasks)

    test_run.results = results
    test_run.finished_at = datetime.now(tz)

    # 统计
    test_run.passed = sum(1 for r in results if r.status == TestStatus.PASSED)
    test_run.failed = sum(1 for r in results if r.status == TestStatus.FAILED)
    test_run.error = sum(1 for r in results if r.status == TestStatus.ERROR)
    test_run.pass_rate = round(test_run.passed / test_run.total * 100, 2) if test_run.total else 0

    if test_run.pass_rate == 100:
        test_run.status = TestStatus.PASSED
    else:
        test_run.status = TestStatus.FAILED

    # 收集异常日志
    test_run.error_logs = [
        {
            "test_case_id": r.test_case_id,
            "test_case_name": r.test_case_name,
            "status": r.status.value,
            "error_message": r.error_message,
            "error_trace": r.error_trace,
            "executed_at": r.executed_at.isoformat() if r.executed_at else None,
        }
        for r in results
        if r.status in (TestStatus.FAILED, TestStatus.ERROR)
    ]

    _test_runs[run_id] = test_run
    _current_stage = PipelineStage.REPORTING
    return test_run
