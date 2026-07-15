import json
import os
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

from app.models.schemas import SourceCodeInfo, CodeAnalysisResult, TestCase, TestStatus
from app.services.llm_service import chat_async


UPLOADS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)


def _get_file_extension(filename: str) -> str:
    return os.path.splitext(filename)[1].lower()


def _is_code_file(ext: str) -> bool:
    return ext in {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs", ".cpp", ".c", ".h", ".cs", ".php", ".rb"}


def _extract_functions_python(content: str) -> list[dict]:
    """从Python代码中提取函数定义"""
    functions = []
    # 匹配函数定义
    func_pattern = re.compile(r'^(\s*)def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]*)\)(?:\s*->\s*([^:]*))?:', re.MULTILINE)
    for match in func_pattern.finditer(content):
        indent = len(match.group(1))
        name = match.group(2)
        args = match.group(3).strip()
        return_type = match.group(4).strip() if match.group(4) else None
        # 提取函数docstring
        start_pos = match.end()
        docstring = ""
        next_lines = content[start_pos:start_pos+500].split('\n')
        for line in next_lines:
            stripped = line.strip()
            if stripped.startswith('"""') or stripped.startswith("'''"):
                docstring = stripped.strip('"\'').strip()
                break
            if stripped and not stripped.startswith('#'):
                break
        functions.append({
            "name": name,
            "args": args,
            "return_type": return_type,
            "docstring": docstring,
            "line": content[:match.start()].count('\n') + 1,
        })
    return functions


def _extract_classes_python(content: str) -> list[dict]:
    """从Python代码中提取类定义"""
    classes = []
    class_pattern = re.compile(r'^class\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\(([^)]*)\))?:', re.MULTILINE)
    for match in class_pattern.finditer(content):
        name = match.group(1)
        bases = match.group(2).strip() if match.group(2) else ""
        # 提取类docstring
        start_pos = match.end()
        docstring = ""
        next_lines = content[start_pos:start_pos+500].split('\n')
        for line in next_lines:
            stripped = line.strip()
            if stripped.startswith('"""') or stripped.startswith("'''"):
                docstring = stripped.strip('"\'').strip()
                break
            if stripped and not stripped.startswith('#'):
                break
        classes.append({
            "name": name,
            "bases": bases,
            "docstring": docstring,
            "line": content[:match.start()].count('\n') + 1,
        })
    return classes


def _extract_api_endpoints(content: str) -> list[dict]:
    """从代码中提取API端点（FastAPI/Flask/Express风格）"""
    endpoints = []
    # FastAPI风格: @app.get("/path")
    fastapi_patterns = [
        (r'@(?:app|router)\.(get|post|put|delete|patch|head|options)\s*\(\s*["\']([^"\']+)["\']', "fastapi"),
    ]
    # Flask风格: @app.route("/path", methods=[...])
    flask_patterns = [
        (r'@app\.route\s*\(\s*["\']([^"\']+)["\'][^)]*methods\s*=\s*\[([^\]]+)\]', "flask"),
    ]
    # Express风格: app.get('/path', ...)
    express_patterns = [
        (r'app\.(get|post|put|delete|patch|head|options)\s*\(\s*["\']([^"\']+)["\']', "express"),
    ]

    for pattern, framework in fastapi_patterns + flask_patterns + express_patterns:
        for match in re.finditer(pattern, content):
            if framework == "fastapi":
                method = match.group(1).upper()
                path = match.group(2)
            elif framework == "flask":
                path = match.group(1)
                methods = match.group(2)
                method = methods.split(',')[0].strip().strip('"\'').upper() if methods else "GET"
            else:  # express
                method = match.group(1).upper()
                path = match.group(2)
            endpoints.append({
                "method": method,
                "path": path,
                "framework": framework,
                "line": content[:match.start()].count('\n') + 1,
            })

    return endpoints


def _extract_imports_python(content: str) -> list[str]:
    """提取Python导入语句"""
    imports = []
    import_pattern = re.compile(r'^(?:import|from)\s+([a-zA-Z_][a-zA-Z0-9_.]*)', re.MULTILINE)
    for match in import_pattern.finditer(content):
        imports.append(match.group(1).strip())
    return list(set(imports))


def analyze_source_code(source_code: str, filename: str) -> CodeAnalysisResult:
    """分析源代码，提取模块、函数、类、API等信息"""
    ext = _get_file_extension(filename)
    language = "python" if ext == ".py" else "javascript" if ext in {".js", ".jsx"} else "typescript" if ext in {".ts", ".tsx"} else ext.lstrip(".")

    result = CodeAnalysisResult(
        filename=filename,
        language=language,
        line_count=source_code.count('\n') + 1,
    )

    if language == "python":
        result.functions = _extract_functions_python(source_code)
        result.classes = _extract_classes_python(source_code)
        result.imports = _extract_imports_python(source_code)
    
    result.api_endpoints = _extract_api_endpoints(source_code)
    
    # 基本功能描述（从docstring和注释中提取）
    docstrings = []
    for func in result.functions or []:
        if func.get("docstring"):
            docstrings.append(func["docstring"])
    for cls in result.classes or []:
        if cls.get("docstring"):
            docstrings.append(cls["docstring"])
    
    result.description = "; ".join(docstrings[:3]) if docstrings else "未找到文档描述"
    result.modules = list(set(result.imports or []))[:10]

    return result


async def analyze_with_llm(source_code: str, filename: str) -> dict:
    """使用LLM对源码进行深度分析"""
    prompt = f"""请分析以下源代码文件，提取关键信息并给出结构化分析：

文件名: {filename}
代码行数: {source_code.count(chr(10)) + 1}

代码内容:
```
{source_code[:3000]}
```

请分析并给出以下内容（用JSON格式）：
{{
  "software_position": "软件定位（一句话描述）",
  "core_functions": ["核心功能1", "核心功能2"],
  "key_modules": ["关键模块1", "关键模块2"],
  "user_requirements": ["用户需求1", "用户需求2"],
  "potential_bugs": ["潜在问题1"],
  "test_suggestions": ["建议测试点1", "建议测试点2"]
}}

只输出JSON，不要任何其他解释。"""

    try:
        response = await chat_async(prompt=prompt, system_prompt="你是一个资深软件架构师和测试专家，擅长分析代码结构、提取功能需求和发现潜在问题。请用中文回答。", temperature=0.3)
        # 尝试提取JSON
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            analysis = json.loads(json_match.group())
            return analysis
    except Exception as e:
        print(f"LLM分析失败: {e}")
    
    # Fallback
    return {
        "software_position": "未通过LLM分析",
        "core_functions": [],
        "key_modules": [],
        "user_requirements": [],
        "potential_bugs": [],
        "test_suggestions": [],
    }


def save_source_code(file_id: str, content: str, filename: str) -> SourceCodeInfo:
    """保存源码文件到本地"""
    tz = timezone(timedelta(hours=8))
    filepath = os.path.join(UPLOADS_DIR, f"{file_id}_{filename}")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    
    return SourceCodeInfo(
        id=file_id,
        filename=filename,
        filepath=filepath,
        language=_get_file_extension(filename).lstrip("."),
        size=len(content),
        uploaded_at=datetime.now(tz),
    )


def list_source_codes() -> list[SourceCodeInfo]:
    """列出所有已上传的源码文件"""
    sources = []
    if not os.path.exists(UPLOADS_DIR):
        return sources
    for filename in os.listdir(UPLOADS_DIR):
        if filename.endswith(('.py', '.js', '.ts', '.java', '.go', '.rs', '.cpp', '.c', '.cs', '.php', '.rb')):
            filepath = os.path.join(UPLOADS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
                file_id = filename.split('_')[0] if '_' in filename else filename
                original_name = '_'.join(filename.split('_')[1:]) if '_' in filename else filename
                sources.append(SourceCodeInfo(
                    id=file_id,
                    filename=original_name,
                    filepath=filepath,
                    language=_get_file_extension(original_name).lstrip("."),
                    size=len(content),
                ))
            except Exception:
                pass
    return sources


class _SourceFileInfo:
    """源码文件信息（简化版）"""
    def __init__(self, filename: str, source_code: str, language: str):
        self.filename = filename
        self.source_code = source_code
        self.language = language


def get_source_code_by_id(file_id: str) -> _SourceFileInfo | None:
    """根据 file_id 获取源码文件内容"""
    if not os.path.exists(UPLOADS_DIR):
        return None
    for filename in os.listdir(UPLOADS_DIR):
        if filename.startswith(file_id + "_") or filename == file_id:
            filepath = os.path.join(UPLOADS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
                original_name = '_'.join(filename.split('_')[1:]) if '_' in filename else filename
                return _SourceFileInfo(
                    filename=original_name,
                    source_code=content,
                    language=_get_file_extension(original_name).lstrip("."),
                )
            except Exception:
                pass
    return None


def list_source_files() -> list[dict]:
    """列出源码文件（简化版，返回字典列表）"""
    files = []
    if not os.path.exists(UPLOADS_DIR):
        return files
    for fn in os.listdir(UPLOADS_DIR):
        if fn.endswith(('.py', '.js', '.ts', '.java', '.go', '.rs', '.cpp', '.c', '.cs', '.php', '.rb')):
            fid = fn.split('_')[0] if '_' in fn else fn
            oname = '_'.join(fn.split('_')[1:]) if '_' in fn else fn
            files.append({"id": fid, "filename": oname, "filepath": os.path.join(UPLOADS_DIR, fn)})
    return files