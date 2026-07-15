"""LLM 服务模块 — 基于 LangChain 封装 DeepSeek-v4-flash API 调用

架构说明:
- 底层使用 langchain-openai 的 ChatOpenAI 作为 LLM 驱动
- 通过阿里云百炼 MaaS 平台的 OpenAI 兼容接口调用 DeepSeek-v4-flash
- 提供同步/异步/流式三种调用方式
"""

import os
import asyncio
import threading
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage


# ======================== 配置管理 ========================

def _get_chat_model(
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> ChatOpenAI:
    """获取 ChatOpenAI 实例（LangChain 标准调用方式）"""
    api_key = os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("LLM_MODEL", "deepseek-v4-flash")

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def get_model_name() -> str:
    """获取当前配置的模型名称"""
    return os.getenv("LLM_MODEL", "deepseek-v4-flash")


# ======================== 核心调用接口 ========================

async def chat_async(
    prompt: str,
    system_prompt: str = "你是一个专业的技术助手，请用中文回答。",
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> str:
    """异步调用 LLM（LangChain ChatOpenAI + 线程池）

    使用 asyncio.to_thread 避免阻塞 FastAPI 事件循环
    """
    model = _get_chat_model(temperature=temperature, max_tokens=max_tokens)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=prompt),
    ]

    def _invoke():
        response = model.invoke(messages)
        return response.content.strip() if response.content else ""

    return await asyncio.to_thread(_invoke)


def chat(
    prompt: str,
    system_prompt: str = "你是一个专业的技术助手，请用中文回答。",
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> str:
    """同步调用 LLM（适合脚本/测试使用）"""
    model = _get_chat_model(temperature=temperature, max_tokens=max_tokens)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=prompt),
    ]
    response = model.invoke(messages)
    return response.content.strip() if response.content else ""


def chat_stream(
    prompt: str,
    system_prompt: str = "你是一个专业的技术助手，请用中文回答。",
    temperature: float = 0.7,
    max_tokens: int = 4096,
):
    """流式调用 LLM（LangChain 的 .stream() 方法）"""
    model = _get_chat_model(temperature=temperature, max_tokens=max_tokens)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=prompt),
    ]

    for chunk in model.stream(messages):
        if chunk.content:
            yield chunk.content


# ======================== LangChain 高级组件导出 ========================

def create_chat_model(temperature: float = 0.7, max_tokens: int = 4096) -> ChatOpenAI:
    """创建 ChatOpenAI 实例供 LangChain Chain/Agent 使用"""
    return _get_chat_model(temperature=temperature, max_tokens=max_tokens)


async def chat_async_stream(
    prompt: str,
    system_prompt: str = "你是一个专业的技术助手，请用中文回答。",
    temperature: float = 0.7,
    max_tokens: int = 4096,
):
    """异步流式调用 LLM（线程+队列，兼容 FastAPI SSE）
    
    使用独立线程运行同步 stream，通过 asyncio.Queue 桥接到异步世界，
    实现边生成边推送的实时流式体验。
    """
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_event_loop()
    
    def _stream_thread():
        try:
            model = _get_chat_model(temperature=temperature, max_tokens=max_tokens)
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=prompt),
            ]
            for chunk in model.stream(messages):
                if chunk.content:
                    loop.call_soon_threadsafe(queue.put_nowait, (False, chunk.content, None))
            loop.call_soon_threadsafe(queue.put_nowait, (True, None, None))
        except Exception as e:
            loop.call_soon_threadsafe(queue.put_nowait, (True, None, e))
    
    threading.Thread(target=_stream_thread, daemon=True).start()
    
    while True:
        done, content, error = await queue.get()
        if done:
            if error is not None:
                raise error
            break
        yield content


__all__ = [
    "chat",
    "chat_async",
    "chat_stream",
    "chat_async_stream",
    "get_model_name",
    "create_chat_model",
]
