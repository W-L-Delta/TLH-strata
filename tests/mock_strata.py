"""Tiny fake Strata server for UI tests (not used in normal operation).

    python tests/mock_strata.py 8091

Implements only the few endpoints TLH-strata reads: /health, /v1/models,
/props and streaming /v1/chat/completions.  The answer includes reasoning,
Markdown, a fenced code block, a table and KaTeX to exercise the renderer.
"""

from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LAST_REQUEST = Path(__file__).with_name("mock-last-request.json")

ANSWER = """## 这是一个测试回答

TLH-strata 已经能把 **Strata 的流式输出** 转成可读的 Markdown。你可以看到：

- `reasoning_content` 被收进折叠的思考过程
- 普通正文增量渲染，带公式 \\(E = mc^2\\) 和行内代码 `temperature`
- 数学公式：

$$\\boxed{\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}}$$

### 一个小代码块

```python
from dataclasses import dataclass


@dataclass
class Chat:
    model: str = "qwen4"
    temperature: float = 0.7

    def greet(self) -> str:
        return f"你好，{self.model}！"  # 中文注释
```

### 一张小表

| 参数 | 值 | 说明 |
| --- | ---: | --- |
| context | 32768 | 上下文窗口 |
| max_tokens | 2048 | 最大输出 |

> 如果这一段能正常显示，说明流式 Markdown、代码高亮、表格和公式都通了。

最后，链接也可以点：[Strata](https://github.com/Niko1221/Strata)。
"""

REASONING = "用户在测试聊天客户端。我应该用一段同时包含标题、列表、代码、表格和公式的回答，检查前端渲染与流式增量是否正常。"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "MockStrata"
    sys_version = ""

    def log_message(self, fmt: str, *args) -> None:
        pass

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._json(200, {"status": "ok", "max_context": 32768, "model": "qwen4-35b-a3b",
                             "family": "qwen4-35b-a3b", "images": False, "api_key": False,
                             "loaded": True, "service": "strata"})
        elif path == "/v1/models":
            self._json(200, {"object": "list", "data": [
                {"id": "qwen4-35b-a3b", "object": "model", "created": 1, "owned_by": "strata",
                 "status": {"value": "loaded"}, "context_length": 32768,
                 "meta": {"n_ctx": 32768}, "aliases": ["qwen4-35b-a3b"]}]})
        elif path == "/props":
            self._json(200, {"build_info": "Strata 0.1.84 (mock)", "total_slots": 1,
                             "default_generation_settings": {"n_ctx": 32768,
                                                             "params": {"temperature": 0.8, "top_p": 0.95, "top_k": 40}}})
        else:
            self._json(404, {"error": {"message": "not found"}})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        if self.path.split("?", 1)[0] != "/v1/chat/completions":
            self._json(404, {"error": {"message": "not found"}})
            return
        LAST_REQUEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        user = ""
        for message in reversed(payload.get("messages") or []):
            if message.get("role") == "user":
                user = str(message.get("content") or "")
                break
        if payload.get("reasoning_effort") == "none":
            reasoning_parts = []
        else:
            reasoning_parts = [REASONING[i:i + 7] for i in range(0, len(REASONING), 7)]
        content_parts = [ANSWER[i:i + 9] for i in range(0, len(ANSWER), 9)]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        base = {"id": "chatcmpl-mock", "object": "chat.completion.chunk", "created": int(time.time()),
                "model": "qwen4-35b-a3b"}
        try:
            first = {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]}
            self.wfile.write(("data: " + json.dumps(first, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.flush()
            for piece in reasoning_parts:
                chunk = {**base, "choices": [{"index": 0, "delta": {"reasoning_content": piece}, "finish_reason": None}]}
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.018)
            for piece in content_parts:
                chunk = {**base, "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.018)
            elapsed_ms = 1480.0
            tokens = 210
            last = {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": max(1, len(user) // 2), "completion_tokens": tokens, "total_tokens": tokens + max(1, len(user) // 2),
                              "completion_tokens_details": {"reasoning_tokens": 73}},
                    "timings": {"prompt_n": max(1, len(user) // 2), "prompt_ms": 210.0, "predicted_n": tokens,
                                "predicted_ms": elapsed_ms, "predicted_per_second": tokens / (elapsed_ms / 1000)}}
            self.wfile.write(("data: " + json.dumps(last, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8091
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"mock Strata on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
