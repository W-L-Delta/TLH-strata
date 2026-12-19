from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tlh_strata.app import App, _SseLines  # noqa: E402
from tlh_strata.config import Config  # noqa: E402
from tlh_strata.store import ConversationStore  # noqa: E402
from tlh_strata.strata import StrataManager  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_defaults_and_patch_persist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(tmp)
            data = cfg.get()
            self.assertEqual(data["strata"]["model"], "UD-IQ4_XS")
            self.assertEqual(data["strata"]["family"], "qwen4-35b-a3b")
            self.assertIsNone(data["chat"]["temperature"])
            self.assertEqual(data["chat"]["max_tokens"], 4096)
            cfg.patch("chat", {"temperature": 0.6, "max_tokens": 4096})
            again = Config(tmp).get()
            self.assertEqual(again["chat"]["temperature"], 0.6)
            self.assertEqual(again["chat"]["max_tokens"], 4096)

    def test_unknown_key_in_file_is_ignored_on_next_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(tmp)
            cfg.patch("chat", {"temperature": 0.5})
            path = Path(tmp) / "config.json"
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["extra_from_future"] = {"x": 1}
            path.write_text(json.dumps(raw), encoding="utf-8")
            again = Config(tmp)
            self.assertIn("extra_from_future", again.get())


class StoreTests(unittest.TestCase):
    def test_conversation_lifecycle_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ConversationStore(tmp)
            conv = store.create()
            self.assertEqual(conv["title"], "新会话")
            user = store.append_message(conv["id"], {"role": "user", "content": "你好，这是一条比较长的第一条消息，用来测试自动标题的截断逻辑是否工作正常。"})
            self.assertIsNotNone(user)
            saved = store.get(conv["id"])
            self.assertEqual(saved["messages"][0]["role"], "user")
            self.assertTrue(saved["title"].startswith("你好"))
            self.assertLessEqual(len(saved["title"]), 31)
            assistant = store.append_message(conv["id"], {"role": "assistant", "content": "你好！"})
            store.update_message(conv["id"], assistant["id"], {"usage": {"completion_tokens": 2}})
            reloaded = ConversationStore(tmp).get(conv["id"])
            self.assertEqual(reloaded["messages"][1]["usage"]["completion_tokens"], 2)
            self.assertEqual(len(reloaded["messages"]), 2)
            self.assertTrue(store.rename(conv["id"], "  新标题  "))
            self.assertEqual(store.get(conv["id"])["title"], "新标题")
            self.assertFalse(store.rename(conv["id"], "   "))
            self.assertTrue(store.delete(conv["id"]))
            self.assertIsNone(store.get(conv["id"]))
            self.assertEqual(store.list_summaries(), [])


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_chat_settings_normalization(self) -> None:
        out = self.app.update_chat_settings({"temperature": "0.70", "max_tokens": "4096",
                                              "reasoning_effort": "off", "system_prompt": "  你是一个助手。 "})
        self.assertEqual(out["chat"]["temperature"], 0.7)
        self.assertEqual(out["chat"]["max_tokens"], 4096)
        self.assertEqual(out["chat"]["reasoning_effort"], "none")
        self.assertEqual(out["chat"]["system_prompt"], "你是一个助手。")
        out = self.app.update_chat_settings({"temperature": "", "reasoning_effort": "auto"})
        self.assertIsNone(out["chat"]["temperature"])
        self.assertIsNone(out["chat"]["reasoning_effort"])

    def test_bad_chat_settings_rejected(self) -> None:
        for payload in ({"temperature": 3}, {"max_tokens": 10}, {"reasoning_effort": "huge"},
                        {"system_prompt": "x" * 17000}, {"foo": "bar"}):
            with self.assertRaises(ValueError):
                self.app.update_chat_settings(payload)
        self.assertIsNone(self.app.config.section("chat").get("temperature"))

    def test_runtime_context_choices(self) -> None:
        with self.assertRaises(ValueError):
            self.app.update_runtime_settings({"context": 1234})
        with self.assertRaises(ValueError):
            self.app.update_runtime_settings({})

    def test_profile_is_display_only_and_validated(self) -> None:
        self.assertEqual(self.app.state()["profile"], {"name": "", "avatar": ""})
        out = self.app.update_profile({"name": "  小明  ", "avatar": ""})
        self.assertEqual(out["profile"], {"name": "小明", "avatar": ""})
        # A small valid data URL is accepted and persisted.
        raw_png = b"\x89PNG\r\n\x1a\n" + b"demo-avatar-bytes"
        data_url = "data:image/png;base64," + base64.b64encode(raw_png).decode("ascii")
        out = self.app.update_profile({"name": "小明", "avatar": data_url})
        self.assertEqual(out["profile"]["avatar"], data_url)
        again = Config(self.tmp.name).section("profile")
        self.assertEqual(again["name"], "小明")
        self.assertEqual(again["avatar"], data_url)
        # Only the display profile changes; model-facing chat settings stay put
        # and the profile never leaks into an upstream model request.
        self.assertEqual(self.app.config.section("chat")["system_prompt"], "")
        self.app.strata.status = lambda: {"upstream_model": "qwen4-model"}  # type: ignore[method-assign]
        _model, payload = self.app._chat_payload([{"role": "user", "content": "你好"}])
        upstream = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn("小明", upstream)
        self.assertNotIn("data:image", upstream)
        self.assertEqual([m["role"] for m in payload["messages"]], ["user"])
        for payload in ({"name": "x" * 21}, {"avatar": "https://example.com/a.png"},
                        {"avatar": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="},
                        {"avatar": "data:image/png;base64,not base64!"}):
            with self.assertRaises(ValueError):
                self.app.update_profile(payload)
        self.assertEqual(self.app.update_profile({"name": ""})["profile"]["name"], "")
        self.assertEqual(self.app.update_profile({"avatar": ""})["profile"]["avatar"], "")

    def test_chat_payload_exposes_only_supported_fields(self) -> None:
        self.app.config.patch("chat", {"temperature": 0.4, "max_tokens": 1024,
                                       "reasoning_effort": "high", "system_prompt": "只回答事实。"})
        self.app.strata.status = lambda: {"upstream_model": "qwen4-model"}  # type: ignore[method-assign]
        messages = [
            {"role": "user", "content": "第一问"},
            {"role": "assistant", "content": "", "error": "failed"},
            {"role": "assistant", "content": "第一答"},
            {"role": "user", "content": "第二问"},
        ]
        model, payload = self.app._chat_payload(messages)
        self.assertEqual(model, "qwen4-model")
        self.assertEqual(payload["messages"][0], {"role": "system", "content": "只回答事实。"})
        self.assertNotIn("error", json.dumps(payload["messages"], ensure_ascii=False))
        self.assertEqual(len(payload["messages"]), 4)
        self.assertEqual(payload["temperature"], 0.4)
        self.assertEqual(payload["reasoning_effort"], "high")
        self.assertEqual(payload["max_tokens"], 1024)
        self.assertTrue(payload["stream"])
        self.assertEqual(payload["stream_options"], {"include_usage": True})


class SseTests(unittest.TestCase):
    def test_lines_survive_split_utf8_and_crlf(self) -> None:
        lines = _SseLines()
        raw = 'data: {"text":"你好"}\r\n\r\ndata: [DONE]\r\n\r\n: keep-alive\r\n\r\ndata: {"n":2}\n\n'.encode()
        got: list[str] = []
        for start, end in ((0, 1), (1, 4), (4, 13), (13, len(raw))):
            got.extend(lines.feed(raw[start:end]))
        got.extend(lines.close())
        self.assertEqual(got, ['{"text":"你好"}', '{"n":2}'])

    def test_no_partial_data_lost(self) -> None:
        lines = _SseLines()
        got = list(lines.feed(b'data: {"a":'))
        self.assertEqual(got, [])
        got.extend(lines.feed(b' 3}\n'))
        got.extend(lines.close())
        self.assertEqual(got, ['{"a": 3}'])


class LaunchArgsTests(unittest.TestCase):
    def test_only_small_supported_set_reaches_strata_launch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(tmp)
            args = StrataManager(cfg).launch_args()
            self.assertIn("--family", args)
            self.assertEqual(args[args.index("--family") + 1], "qwen4-35b-a3b")
            self.assertEqual(args[args.index("--model") + 1], "UD-IQ4_XS")
            self.assertEqual(args[args.index("--context") + 1], "32768")
            self.assertIn("--no-api-key", args)
            self.assertIn("--yes", args)
            self.assertIn("--no-tui", args)
            self.assertNotIn("--restart", args)
            self.assertIn("--restart", StrataManager(cfg).launch_args(restart=True))
            for forbidden in ("--n-gpu-layers", "--cpu-moe", "--cache-type-k", "--flash-attn", "--spec-type"):
                self.assertNotIn(forbidden, args)


if __name__ == "__main__":
    unittest.main()
