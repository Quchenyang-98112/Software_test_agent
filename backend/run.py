"""启动入口 — 单 worker + 线程池处理 LLM 避免阻塞"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        workers=1,          # 单 worker 保证内存状态一致
        reload=False,
        log_level="info",
    )
