"""Pydantic 数据模型定义"""
from __future__ import annotations

from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime
from typing import Optional


# ======================== 枚举 ========================

class TestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class DocType(str, Enum):
    DEV_MANUAL = "dev_manual"
    USER_GUIDE = "user_guide"
    TEST_REPORT = "test_report"


class TestCaseType(str, Enum):
    UNIT = "unit"
    BOUNDARY = "boundary"
    INTEGRATION = "integration"
    PERFORMANCE = "performance"
    SECURITY = "security"


class TestPhase(str, Enum):
    """测试阶段"""
    UNIT = "unit"               # 单元测试
    INTEGRATION = "integration" # 集成测试
    SYSTEM = "system"           # 系统测试
    ACCEPTANCE = "acceptance"   # 验收测试


class Priority(str, Enum):
    """优先级 P0最高"""
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class DefectSeverity(str, Enum):
    """缺陷严重程度"""
    CRITICAL = "critical"       # 致命
    MAJOR = "major"             # 严重
    MINOR = "minor"             # 一般
    TRIVIAL = "trivial"         # 轻微


class DocCategory(str, Enum):
    """文档类别"""
    REQUIREMENT = "requirement"       # 需求文档
    TEST_PLAN = "test_plan"           # 测试计划书
    TEST_CASE = "test_case"           # 用例设计文档
    EXECUTION_LOG = "execution_log"   # 执行日志
    EXECUTION_RESULT = "execution_result"  # 执行结果
    DEFECT_REPORT = "defect_report"   # 缺陷报告
    TEST_REPORT = "test_report"       # 测试报告


class SourceCodeInfo(BaseModel):
    id: str
    filename: str
    filepath: str
    language: str
    size: int
    uploaded_at: Optional[datetime] = None


class CodeAnalysisResult(BaseModel):
    filename: str
    language: str
    line_count: int
    description: str = ""
    functions: Optional[list[dict]] = None
    classes: Optional[list[dict]] = None
    imports: Optional[list[str]] = None
    modules: Optional[list[str]] = None
    api_endpoints: Optional[list[dict]] = None


class GeneratedTestCase(BaseModel):
    id: str
    name: str
    description: str
    case_type: TestCaseType
    test_type: str = "http"  # "http" | "local_python"
    method: str = "GET"
    url: str = ""
    headers: dict[str, str] = {}
    body: Optional[dict] = None
    expected_status: int = 200
    expected_response_contains: Optional[str] = None
    boundary_values: Optional[list] = None
    source_function: Optional[str] = None
    python_code: Optional[str] = None  # 当 test_type=local_python 时执行的代码
    expected_output: Optional[str] = None



class PipelineStage(str, Enum):
    AUDIT = "audit"
    DEPLOY_TO_TEST = "deploy_to_test"
    TESTING = "testing"
    REPORTING = "reporting"
    APPROVAL = "approval"
    MERGE_DEPLOY = "merge_deploy"
    DOCUMENTATION = "documentation"
    COMPLETED = "completed"


# ======================== 测试用例 ========================

class TestCase(BaseModel):
    id: str
    name: str
    description: str = ""
    test_type: str = "http"  # "http" | "local_python"
    method: str = "GET"
    url: str
    headers: dict[str, str] = {}
    body: Optional[dict] = None
    expected_status: int = 200
    expected_response_contains: Optional[str] = None
    timeout: int = 30
    python_code: Optional[str] = None
    expected_output: Optional[str] = None


class TestCaseCreate(BaseModel):
    name: str
    description: str = ""
    test_type: str = "http"
    method: str = "GET"
    url: str
    headers: dict[str, str] = {}
    body: Optional[dict] = None
    expected_status: int = 200
    expected_response_contains: Optional[str] = None
    timeout: int = 30
    python_code: Optional[str] = None
    expected_output: Optional[str] = None


# ======================== 测试结果 ========================

class TestResult(BaseModel):
    test_case_id: str
    test_case_name: str
    status: TestStatus
    duration_ms: float = 0.0
    actual_status: Optional[int] = None
    actual_response: Optional[str] = None
    error_message: Optional[str] = None
    error_trace: Optional[str] = None
    executed_at: Optional[datetime] = None


class TestRun(BaseModel):
    id: str
    name: str
    status: TestStatus
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    total: int = 0
    passed: int = 0
    failed: int = 0
    error: int = 0
    pass_rate: float = 0.0
    results: list[TestResult] = []
    error_logs: list[dict] = []


# ======================== 报告 ========================

class ReportSummary(BaseModel):
    run_id: str
    run_name: str
    total_tests: int
    passed: int
    failed: int
    errors: int
    pass_rate: float
    duration_seconds: float
    generated_at: datetime


class ErrorDetail(BaseModel):
    test_case_id: str
    test_case_name: str
    error_type: str
    error_message: str
    stack_trace: Optional[str] = None


class Report(BaseModel):
    id: str
    summary: ReportSummary
    error_details: list[ErrorDetail] = []
    recommendations: list[str] = []
    is_100_percent_pass: bool = False
    ready_for_approval: bool = False


# ======================== 审批 ========================

class ApprovalRequest(BaseModel):
    run_id: str
    approver: str = "QA-Agent"
    comments: str = ""


class ApprovalResponse(BaseModel):
    id: str
    run_id: str
    report_id: Optional[str] = None
    status: ApprovalStatus
    approver: str
    comments: str
    approved_at: Optional[datetime] = None
    pipeline_stage: PipelineStage = PipelineStage.APPROVAL


# ======================== 文档 ========================

class DocumentGenerateRequest(BaseModel):
    doc_type: DocType
    version: str = "1.0.0"


class Document(BaseModel):
    id: str
    doc_type: DocType
    title: str
    version: str
    content: str
    generated_at: datetime


# ======================== 流水线状态 ========================

class PipelineState(BaseModel):
    current_stage: PipelineStage
    test_run: Optional[TestRun] = None
    report: Optional[Report] = None
    approval: Optional[ApprovalResponse] = None
    documents: list[Document] = []
    error_message: Optional[str] = None


# ======================== 需求文档 ========================

class RequirementDocument(BaseModel):
    id: str
    title: str
    filename: str
    content: str = ""
    summary: str = ""                         # 需求摘要
    uploaded_at: datetime = Field(default_factory=datetime.now)
    source: str = "manual"                    # "manual" | "agent" (同事Agent输出)
    status: str = "active"                    # 待接入同事Agent时使用


# ======================== 测试计划 ========================

class TestPlanGenerateRequest(BaseModel):
    """测试计划生成请求"""
    requirement_ids: list[str] = []           # 关联的需求文档ID
    source_file_ids: list[str] = []           # 关联的源码文件ID
    constraints: str = ""                     # 用户自定的约束条件
    test_scope: str = ""                      # 测试范围描述
    test_strategy: str = "comprehensive"      # 测试策略: comprehensive/risk_based/functional
    target_env: str = "test"                  # 目标环境: test/staging/production


class TestPlan(BaseModel):
    id: str
    title: str
    version: str = "1.0"
    content: str                              # 测试计划书正文 (Markdown)
    test_scope: str = ""
    test_strategy: str = "comprehensive"
    constraints: str = ""
    requirement_ids: list[str] = []
    source_file_ids: list[str] = []
    generated_at: datetime = Field(default_factory=datetime.now)
    status: str = "draft"                     # draft/reviewed/approved


# ======================== 结构化测试用例（9列表格） ========================

class StructuredTestCase(BaseModel):
    """工程化测试用例——9列表格格式"""
    id: str
    case_number: str = ""                     # 用例编号: 项目_模块_编号
    test_phase: TestPhase = TestPhase.UNIT    # 用例阶段: 单元/集成/系统/验收
    case_title: str                           # 用例标题: 预期结果(测试点)
    module: str = ""                          # 所属项目/模块
    priority: Priority = Priority.P2          # 优先级: P0-P4
    preconditions: str = ""                   # 前置条件
    test_steps: str = ""                      # 测试步骤
    test_data: str = ""                       # 测试数据
    expected_result: str = ""                 # 预期结果
    # 执行相关
    test_type: str = "http"                   # "http" | "local_python"
    method: str = "GET"
    url: str = ""
    headers: dict[str, str] = Field(default_factory=dict)
    body: Optional[dict] = None
    expected_status: int = 200
    python_code: Optional[str] = None
    # 来源
    source: str = "llm"                       # "rule" | "llm" | "manual"
    created_at: datetime = Field(default_factory=datetime.now)


class StructuredTestCaseCreate(BaseModel):
    """创建/更新结构化测试用例"""
    case_number: str = ""
    test_phase: TestPhase = TestPhase.UNIT
    case_title: str
    module: str = ""
    priority: Priority = Priority.P2
    preconditions: str = ""
    test_steps: str = ""
    test_data: str = ""
    expected_result: str = ""
    test_type: str = "http"
    method: str = "GET"
    url: str = ""
    headers: dict[str, str] = Field(default_factory=dict)
    body: Optional[dict] = None
    expected_status: int = 200
    python_code: Optional[str] = None


class TestCaseDesignRequest(BaseModel):
    """用例设计生成请求"""
    source_file_ids: list[str] = []
    requirement_ids: list[str] = []
    test_plan_id: str = ""
    generate_rule: bool = True                # 是否使用规则引擎
    generate_llm: bool = True                 # 是否使用 LLM
    constraints: str = ""                     # 附加约束条件
    total_count: int = 50                     # 期望生成总数


class TestCaseDesignResult(BaseModel):
    """用例设计生成结果"""
    cases: list[StructuredTestCase]
    rule_count: int
    llm_count: int
    total: int
    thinking: str = ""


# ======================== 测试执行 ========================

class TestExecutionRequest(BaseModel):
    """测试执行请求"""
    case_ids: list[str] = []                  # 要执行的用例ID列表
    phases: list[TestPhase] = Field(default_factory=lambda: [
        TestPhase.UNIT, TestPhase.INTEGRATION, TestPhase.SYSTEM, TestPhase.ACCEPTANCE
    ])
    target_url: str = "http://localhost:8000"
    parallel: bool = False                    # 是否并行执行


class TestExecutionLog(BaseModel):
    """测试执行日志条目"""
    timestamp: datetime = Field(default_factory=datetime.now)
    phase: TestPhase
    case_id: str
    case_number: str = ""
    case_title: str = ""
    message: str
    level: str = "info"                       # info/warning/error/success


class TestExecutionResult(BaseModel):
    """单条用例执行结果（结构化）"""
    case_id: str
    case_number: str
    case_title: str
    test_phase: TestPhase
    status: TestStatus
    duration_ms: float = 0.0
    actual_status: Optional[int] = None
    actual_response: Optional[str] = None
    error_message: Optional[str] = None
    executed_at: Optional[datetime] = None


class TestExecutionRun(BaseModel):
    """一次完整的分阶段测试执行"""
    id: str
    status: TestStatus = TestStatus.PENDING
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    phases_completed: list[TestPhase] = []
    current_phase: Optional[TestPhase] = None
    total: int = 0
    passed: int = 0
    failed: int = 0
    error: int = 0
    pass_rate: float = 0.0
    results: list[TestExecutionResult] = []
    logs: list[TestExecutionLog] = []


# ======================== 缺陷管理 ========================

class TestDefect(BaseModel):
    """测试缺陷"""
    id: str
    case_id: str
    case_number: str = ""
    case_title: str = ""
    test_phase: TestPhase = TestPhase.UNIT
    severity: DefectSeverity = DefectSeverity.MINOR
    description: str = ""                     # 缺陷描述
    actual_result: str = ""                   # 实际结果
    expected_result: str = ""                 # 预期结果
    steps_to_reproduce: str = ""              # 复现步骤
    source_file: str = ""                     # 相关源码文件
    status: str = "open"                      # open/fixed/verified/closed
    detected_at: datetime = Field(default_factory=datetime.now)


class DefectReport(BaseModel):
    """缺陷报告"""
    id: str
    execution_run_id: str
    title: str
    summary: str = ""                         # 缺陷摘要
    total_defects: int = 0
    critical_count: int = 0
    major_count: int = 0
    minor_count: int = 0
    trivial_count: int = 0
    defects: list[TestDefect] = []
    generated_at: datetime = Field(default_factory=datetime.now)
    content: str = ""                         # 报告正文(Markdown)


# ======================== 综合测试报告 ========================

class ComprehensiveReport(BaseModel):
    """综合测试报告——汇总全流程所有产出物"""
    id: str
    title: str
    version: str = "1.0"
    # 信息来源
    requirement_ids: list[str] = []
    source_file_ids: list[str] = []
    test_plan_id: str = ""
    test_case_design_ids: list[str] = []
    execution_run_ids: list[str] = []
    defect_report_id: str = ""
    # 内容
    content: str = ""                         # 报告正文(Markdown)
    summary: str = ""                         # 摘要
    generated_at: datetime = Field(default_factory=datetime.now)
    status: str = "draft"


# ======================== 通用响应 ========================

class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None
    timestamp: datetime = Field(default_factory=datetime.now)
