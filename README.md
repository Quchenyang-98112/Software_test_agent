# Software Test Agent

基于 **LangChain + LangGraph** 的工程化软件测试 Agent 平台，覆盖从需求到报告的全流程自动化测试闭环。

![Version](https://img.shields.io/badge/version-4.0.0-blue)
![Python](https://img.shields.io/badge/python-3.12+-green)
![Node](https://img.shields.io/badge/node-18+-green)
![FastAPI](https://img.shields.io/badge/fastapi-0.139-009688)
![React](https://img.shields.io/badge/react-18.3-61dafb)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## 核心流水线

```
需求文档管理 → 测试计划编写 → 用例设计编写 → 测试用例执行 → 缺陷管理 → 综合测试报告
     │              │              │              │              │             │
    上传/查看    LLM约束生成   静态+LLM双轨    4阶段依次执行  自动汇总缺陷  全量文档聚合
                 Markdown下载   9列表格CRUD    实时日志展示   LLM分析报告   Markdown下载
```

| 序号 | 模块 | 说明 |
|------|------|------|
| 1 | **需求文档管理** | 上传需求文档（.md/.txt/.docx/.pdf），预留 API 对接同事开发的需求分析 Agent |
| 2 | **测试计划编写** | 基于需求 + 源码 + 用户约束条件，调用 LLM 流式生成测试计划书，支持 Markdown 下载 |
| 3 | **用例设计编写** | 规则引擎（静态分析）+ LLM（动态生成）双轨策略，9 列表格展示（编号/阶段/标题/模块/优先级/前置条件/步骤/数据/预期），CRUD + CSV 下载 |
| 4 | **测试用例执行** | 按 单元→集成→系统→验收 四阶段依次执行，实时推送日志（搜索+下载），执行结果结构化展示 |
| 5 | **缺陷管理** | 自动从失败用例聚合生成缺陷报告，LLM 分析修复建议，支持 Markdown 下载 |
| 6 | **综合测试报告** | 汇总全部环节产出物，LLM 生成 9 章节结构化的测试报告，支持下载 |

### 用例设计 9 列表格规范

| 列名 | 说明 |
|------|------|
| 用例编号 | `项目_模块_编号` 格式 |
| 用例阶段 | 单元测试 / 集成测试 / 系统测试 / 验收测试 |
| 用例标题 | 预期结果（测试点） |
| 项目/模块 | 所属项目或模块 |
| 优先级 | P0（最高）~ P4 |
| 前置条件 | 执行用例前需满足的条件 |
| 测试步骤 | 描述具体操作步骤 |
| 测试数据 | 操作所涉及的数据 |
| 预期结果 | 期望达到的结果 |

---

## 技术栈

| 层级 | 技术 |
|------|------|
| **前端** | React 18 + TypeScript + Vite 6 + React Router 6 |
| **后端** | FastAPI + Uvicorn + Pydantic |
| **Agent** | LangChain + LangGraph (StateGraph 7 节点编排) |
| **LLM** | DeepSeek-v4-flash（阿里云百炼 MaaS，OpenAI 兼容接口） |
| **通信** | REST API + SSE (流式推送) |

---

## 项目结构

```
Software_test_agent/
├── backend/
│   ├── app/
│   │   ├── api/                     # API 路由层（10 个模块）
│   │   │   ├── requirements.py      # 需求文档 CRUD
│   │   │   ├── test_plans.py        # 测试计划生成
│   │   │   ├── test_case_design.py  # 用例设计生成
│   │   │   ├── test_execution.py    # 基础测试执行
│   │   │   ├── test_execution_v2.py # 分阶段测试执行
│   │   │   ├── defects.py           # 缺陷报告管理
│   │   │   ├── comprehensive_reports.py # 综合报告
│   │   │   ├── source_analysis.py   # 源码上传/分析
│   │   │   ├── reports.py           # 测试报告
│   │   │   ├── approval.py          # 审批上线
│   │   │   └── documentation.py     # 文档生成
│   │   ├── services/                # 业务逻辑层（13 个服务）
│   │   │   ├── llm_service.py       # LLM 调用封装
│   │   │   ├── agent_pipeline.py    # LangGraph Agent 编排
│   │   │   ├── code_analyzer.py     # 源码静态分析
│   │   │   ├── test_case_generator.py    # 用例生成
│   │   │   ├── test_case_design_service.py # 用例设计服务
│   │   │   ├── test_execution_service.py   # 测试执行服务
│   │   │   ├── test_plan_service.py        # 测试计划服务
│   │   │   ├── requirement_service.py      # 需求管理服务
│   │   │   ├── defect_service.py           # 缺陷管理服务
│   │   │   ├── comprehensive_report_service.py # 综合报告服务
│   │   │   ├── report_generator.py         # 报告生成
│   │   │   ├── doc_generator.py            # 文档生成
│   │   │   └── test_runner.py             # 测试运行器
│   │   ├── models/
│   │   │   └── schemas.py          # Pydantic 数据模型
│   │   ├── data/
│   │   │   └── test_cases.py       # 用例数据
│   │   └── main.py                 # FastAPI 入口
│   ├── uploads/                    # 源码文件上传目录
│   ├── run.py                      # 启动脚本
│   └── .env                        # 环境变量（不纳入版本控制）
├── frontend/
│   └── src/
│       ├── pages/                   # 10 个页面
│       │   ├── Dashboard.tsx
│       │   ├── Requirements.tsx
│       │   ├── TestPlan.tsx
│       │   ├── TestCaseDesign.tsx
│       │   ├── TestExecution.tsx
│       │   ├── DefectManagement.tsx
│       │   ├── ComprehensiveReport.tsx
│       │   ├── TestReport.tsx
│       │   ├── Approval.tsx
│       │   └── Documents.tsx
│       ├── components/              # Layout / StatusBadge 等
│       ├── services/api.ts          # API 调用封装
│       ├── types/index.ts           # TypeScript 类型定义
│       └── index.css                # 全局样式
├── guess_number_game.py             # Agent 测试演示样本
├── bookstore_api.py                 # 书店 API 示例
├── requirements.txt
└── README.md
```

---

## 快速开始

### 环境要求

- **Python** 3.12+
- **Node.js** 18+
- **Conda**（推荐）

### 1. 克隆仓库

```bash
git clone https://github.com/Quchenyang-98112/Software_test_agent.git
cd Software_test_agent
```

### 2. 后端配置

```bash
cd backend

# 创建并激活 conda 环境
conda create -n agent-demo-313 python=3.13 -y
conda activate agent-demo-313

# 安装依赖
pip install -r ../requirements.txt

# 配置环境变量（复制 .env.example 或自行创建 backend/.env）
```

`backend/.env` 文件示例：

```env
# 目标测试 URL
TEST_BASE_URL=http://localhost:8000

# LLM 配置（阿里云百炼 OpenAI 兼容接口）
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxx
OPENAI_BASE_URL=https://llm-xxx.xxx.aliyuncs.com/compatible-mode/v1
LLM_MODEL=deepseek-v4-flash
```

### 3. 启动后端

```bash
cd backend
conda activate agent-demo-313
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

后端运行在 `http://localhost:8000`，API 文档自动生成于 `http://localhost:8000/docs`。

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端运行在 `http://localhost:3000`。

---

## Agent 流水线架构

基于 LangGraph `StateGraph` 的 7 节点编排流水线：

```
源码上传 → save_source → analyze_code → llm_analysis → generate_tests → execute_tests → generate_report → finish
```

- **save_source**: 保存上传的源码文件
- **analyze_code**: 静态代码分析（AST 解析）
- **llm_analysis**: LLM 深度分析代码逻辑
- **generate_tests**: 生成测试用例（规则引擎 + LLM）
- **execute_tests**: 执行测试用例（分 4 阶段）
- **generate_report**: 生成测试报告
- **finish**: 流水线完成

---

## LLM 接入

本平台通过阿里云百炼 MaaS 的 OpenAI 兼容接口调用 DeepSeek-v4-flash 模型，如需切换模型或平台：

1. 修改 `OPENAI_BASE_URL` 指向目标平台
2. 修改 `LLM_MODEL` 为目标模型名称
3. 支持任何 OpenAI 兼容接口（如通义千问、ChatGPT、本地 Ollama 等）

---

## 示例 Demo

项目附带两个示例程序供测试：

- **`guess_number_game.py`** — 猜数字游戏（含类定义 + CLI + API 接口），用于演示源码分析 → 用例生成 → 执行测试全流程
- **`bookstore_api.py`** — 书店 API 示例，含 CRUD 接口

---

## License

MIT
