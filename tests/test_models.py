from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tlh_strata.app import App
from tlh_strata.config import Config
from tlh_strata.strata import (
    StrataError,
    StrataManager,
    clean_model_label,
    normalize_model_path,
)
from tlh_strata.workspaces import list_filesystem


class ModelPathTests(unittest.TestCase):
    def test_accepts_absolute_model_files_and_directories_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("tuned.GGUF", "packed.strata"):
                file = base / name
                file.write_bytes(b"placeholder")
                self.assertEqual(normalize_model_path(str(file)), str(file.resolve()))
                self.assertEqual(normalize_model_path("  " + str(file) + " "), str(file.resolve()))
            folder = base / "shards"
            folder.mkdir()
            self.assertEqual(normalize_model_path(str(folder)), str(folder.resolve()))
            txt = base / "not-a-model.txt"
            txt.write_text("x", encoding="utf-8")
            for bad in (str(txt), str(base / "missing.gguf"), "relative.gguf", "", None, 42,
                        str(folder) + "\x00x", str(base.anchor)):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    normalize_model_path(bad)

    def test_label_is_one_printable_line_at_most_80_chars(self) -> None:
        self.assertEqual(clean_model_label("  My / Tuned\\Build \n v2  "), "My Tuned Build v2")
        self.assertEqual(clean_model_label("a\x00b\x1bc"), "a b c")
        self.assertEqual(len(clean_model_label("x" * 200)), 80)
        self.assertEqual(clean_model_label(None), "")

    def test_browser_lists_model_files_only_in_model_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "sub").mkdir()
            (base / "a.gguf").write_bytes(b"abc")
            (base / "b.STRATA").write_bytes(b"12345")
            (base / "notes.txt").write_text("not listed", encoding="utf-8")
            plain = list_filesystem(str(base))
            self.assertEqual([e["name"] for e in plain["entries"]], ["sub"])
            models = list_filesystem(str(base), model_files=True)
            self.assertEqual([e["name"] for e in models["entries"]], ["sub", "a.gguf", "b.STRATA"])
            self.assertTrue(models["entries"][0]["dir"])
            self.assertEqual(models["entries"][1], {"name": "a.gguf", "dir": False, "size": 3})
            self.assertEqual(models["entries"][2]["size"], 5)
            self.assertNotIn("abc", str(models))


class ModelLaunchArgsTests(unittest.TestCase):
    def test_official_mode_remains_family_and_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            args = StrataManager(Config(tmp)).launch_args()
            self.assertIn("--family", args)
            self.assertEqual(args[args.index("--family") + 1], "qwen4-35b-a3b")
            self.assertIn("--model", args)
            self.assertEqual(args[args.index("--model") + 1], "UD-IQ4_XS")
            self.assertNotIn("--model-path", args)
            self.assertNotIn("--custom-label", args)

    def test_local_model_mode_uses_strata_discovered_base_and_never_copies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Config(tmp)
            cfg.patch("strata", {
                "model_path": r"D:\models\my-finetune.gguf", "custom_label": "My Tuned Qwen",
                "custom_family": "qwen36", "custom_model": "UD-Q4_K_XL",
            })
            args = StrataManager(cfg).launch_args(restart=True)
            self.assertEqual(args[0], "launch")
            self.assertEqual(args[args.index("--family") + 1], "qwen36")
            self.assertEqual(args[args.index("--model") + 1], "UD-Q4_K_XL")
            self.assertEqual(args[args.index("--model-path") + 1], r"D:\models\my-finetune.gguf")
            self.assertEqual(args[args.index("--custom-label") + 1], "My Tuned Qwen")
            self.assertIn("--restart", args)
            self.assertIn("--no-api-key", args)
            self.assertNotIn("qwen4-35b-a3b", args)
            self.assertNotIn("UD-IQ4_XS", args)
            # Planning is read-only: --plan, never --restart.
            plan_args = StrataManager(cfg)._build_launch_args(plan=True)
            self.assertIn("--plan", plan_args)
            self.assertNotIn("--restart", plan_args)
            # Resetting to official is just clearing the local-file config.
            cfg.patch("strata", {"model_path": "", "custom_label": "", "custom_family": "", "custom_model": ""})
            official = StrataManager(cfg).launch_args()
            self.assertNotIn("--model-path", official)
            self.assertEqual(official[official.index("--family") + 1], "qwen4-35b-a3b")

    def test_inspect_calls_only_strata_plan_queries_and_returns_inferred_candidate(self) -> None:
        import_plan = {
            "ok": True,
            "plan": {
                "file_kind": "gguf", "file_count": 1, "total_bytes": 42,
                "file_set_status": "plausible", "messages": ["untested build"], "issues": [], "plain_issues": [],
                "candidate_selection": {"family": "qwen36", "model": "UD-Q4_K_XL",
                                        "family_title": "Qwen3.6-35B-A3B", "suggested_label": "Qwen3.6-35B-A3B"},
            },
        }
        launch_plan = {
            "ok": True,
            "plan": {"model": {"title": "Qwen3.6-35B-A3B UD-Q4_K_XL", "family": "qwen36",
                               "model": "UD-Q4_K_XL", "model_gb": 22.9},
                     "settings": {"family": "qwen36", "model": "UD-Q4_K_XL", "custom_label": "Qwen3.6-35B-A3B"},
                     "download": {"gb": 0, "engine_missing": True},
                     "warnings": ["check answers"]},
        }
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            model_file = base / "tuned.gguf"
            model_file.write_bytes(b"dummy")
            manager = StrataManager(Config(base / "data"))

            def fake(args, timeout=60.0):
                calls.append(list(args))
                return import_plan if len(calls) == 1 else launch_plan

            with mock.patch.object(manager, "_run_cli_json", side_effect=fake):
                info = manager.inspect_model_file(str(model_file))
            self.assertTrue(info["accepted"])
            self.assertEqual(info["candidate"], {"family": "qwen36", "model": "UD-Q4_K_XL",
                                                 "family_title": "Qwen3.6-35B-A3B", "suggested_label": "Qwen3.6-35B-A3B"})
            self.assertTrue(info["launch_plan"]["engine_missing"])
            self.assertIn("untested build", info["messages"])
            self.assertIn("check answers", info["messages"])
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][:3], ["models", "import", "--plan"])
            self.assertIn("--json", calls[0])
            self.assertEqual(calls[1][0], "launch")
            self.assertIn("--plan", calls[1])
            self.assertNotIn("--restart", calls[1])
            self.assertEqual(calls[1][calls[1].index("--model-path") + 1], str(model_file.resolve()))
            self.assertEqual(calls[1][calls[1].index("--family") + 1], "qwen36")
            self.assertEqual(calls[1][calls[1].index("--model") + 1], "UD-Q4_K_XL")
            self.assertEqual(calls[1][calls[1].index("--custom-label") + 1], "Qwen3.6-35B-A3B")

    def test_inspect_reports_unsupported_file_without_launch_plan(self) -> None:
        rejected = {"ok": False, "plan": {"candidate_selection": None, "messages": ["this model type is not supported"],
                                           "issues": ["unsupported_architecture"], "plain_issues": []}}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.gguf"
            file.write_bytes(b"x")
            manager = StrataManager(Config(Path(tmp) / "data"))
            with mock.patch.object(manager, "_run_cli_json", return_value=rejected) as call:
                info = manager.inspect_model_file(str(file))
            self.assertFalse(info["accepted"])
            self.assertIsNone(info["candidate"])
            self.assertIn("not supported", info["messages"][0])
            self.assertEqual(info["issues"], ["unsupported_architecture"])
            call.assert_called_once()


class ModelSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.app = App(self.base / "data")
        self.model_file = self.base / "local.gguf"
        self.model_file.write_bytes(b"dummy")
        self.info = {
            "path": str(self.model_file.resolve()), "accepted": True, "candidate": {
                "family": "qwen36", "model": "UD-Q4_K_XL", "family_title": "Qwen3.6-35B-A3B",
                "suggested_label": "Qwen3.6-35B-A3B",
            },
            "messages": ["untested"], "launch_plan": {"title": "Qwen3.6 UD-Q4_K_XL"},
        }
        self.summary = {"title": "Qwen3.6 UD-Q4_K_XL", "family": "qwen36", "model": "UD-Q4_K_XL",
                        "model_gb": 22.9, "engine_missing": True, "warnings": []}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_apply_uses_inferred_fields_persists_and_restarts_then_reset(self) -> None:
        with mock.patch.object(self.app.strata, "inspect_model_file", return_value=self.info) as inspect, \
             mock.patch.object(self.app.strata, "plan_custom_model", return_value=self.summary) as plan, \
             mock.patch.object(self.app.strata, "health", return_value={"status": "ok"}), \
             mock.patch.object(self.app.strata, "start", return_value=True) as start:
            reply = self.app.update_model_settings({"model_path": str(self.model_file), "custom_label": "  我的 / 模型  "})
            self.assertTrue(reply["ok"] and reply["changed"] and reply["restart_started"])
            self.assertEqual(reply["custom_label"], "我的 模型")
            cfg = Config(self.app.config.data_dir).section("strata")
            self.assertEqual(cfg["model_path"], str(self.model_file.resolve()))
            self.assertEqual(cfg["custom_label"], "我的 模型")
            self.assertEqual((cfg["custom_family"], cfg["custom_model"]), ("qwen36", "UD-Q4_K_XL"))
            inspect.assert_called_once_with(str(self.model_file))
            plan.assert_called_once_with(path=str(self.model_file.resolve()), family="qwen36",
                                         model="UD-Q4_K_XL", label="我的 模型")
            start.assert_called_once_with(restart=True)
            state = self.app.state()
            self.assertEqual(state["runtime"]["model_path"], str(self.model_file.resolve()))
            self.assertEqual(state["runtime"]["custom_label"], "我的 模型")
            status = self.app.strata.status()
            self.assertTrue(status["model_is_custom"])
            self.assertEqual(status["model"], "我的 模型")
            self.assertEqual(status["model_path"], str(self.model_file.resolve()))

            # Same values again: no extra restart.
            again = self.app.update_model_settings({"model_path": str(self.model_file), "custom_label": "我的 模型"})
            self.assertTrue(again["ok"] and not again["changed"] and not again["restart_started"])
            self.assertEqual(start.call_count, 1)
            # Empty path resets all local-file fields and restarts with official args.
            reset = self.app.update_model_settings({"model_path": "", "custom_label": ""})
            self.assertTrue(reset["ok"] and reset["changed"] and reset["restart_started"])
            cfg = Config(self.app.config.data_dir).section("strata")
            self.assertEqual([cfg[k] for k in ("model_path", "custom_label", "custom_family", "custom_model")], ["", "", "", ""])
            self.assertEqual(Config(self.app.config.data_dir).section("strata")["model"], "UD-IQ4_XS")
            self.assertEqual(start.call_count, 2)
            self.assertNotIn("--model-path", self.app.strata.launch_args())
            # Already official: no-op.
            noop = self.app.update_model_settings({"model_path": ""})
            self.assertTrue(noop["ok"] and not noop["changed"])
            self.assertEqual(start.call_count, 2)

    def test_rejected_or_busy_never_changes_config(self) -> None:
        bad = {"path": str(self.model_file), "accepted": False, "messages": ["unsupported model"], "candidate": None}
        with mock.patch.object(self.app.strata, "inspect_model_file", return_value=bad), \
             mock.patch.object(self.app.strata, "start", return_value=True) as start:
            with self.assertRaises(ValueError) as ctx:
                self.app.update_model_settings({"model_path": str(self.model_file)})
            self.assertIn("unsupported model", str(ctx.exception))
            start.assert_not_called()
            self.assertEqual(self.app.config.section("strata")["model_path"], "")
        with mock.patch.object(self.app.strata, "inspect_model_file", return_value=self.info), \
             mock.patch.object(self.app.strata, "plan_custom_model", return_value=self.summary), \
             mock.patch.object(self.app.strata, "health", return_value={"status": "ok"}), \
             mock.patch.object(self.app.strata, "start", return_value=False) as start:
            busy = self.app.update_model_settings({"model_path": str(self.model_file), "custom_label": "x"})
            self.assertFalse(busy["ok"])
            self.assertTrue(busy["busy"])
            self.assertEqual(self.app.config.section("strata")["model_path"], "")
            start.assert_called_once_with(restart=True)
        # An active generation blocks before planning/restarting.
        self.assertTrue(self.app._claim("active-conv"))
        try:
            with mock.patch.object(self.app.strata, "inspect_model_file", return_value=self.info) as inspect, \
                 mock.patch.object(self.app.strata, "start", return_value=True) as start:
                busy = self.app.update_model_settings({"model_path": str(self.model_file)})
                self.assertFalse(busy["ok"] and busy.get("busy"))
                inspect.assert_not_called()
                start.assert_not_called()
        finally:
            self.app._release("active-conv")
        with mock.patch.object(self.app.strata, "inspect_model_file", side_effect=StrataError("Strata CLI unavailable")):
            with self.assertRaises(ValueError) as ctx:
                self.app.inspect_model_file({"path": "x"})
            self.assertIn("unavailable", str(ctx.exception))
        with mock.patch.object(self.app.strata, "inspect_model_file", return_value=self.info), \
             mock.patch.object(self.app.strata, "plan_custom_model", side_effect=StrataError("not compatible")):
            with self.assertRaises(ValueError) as ctx:
                self.app.update_model_settings({"model_path": str(self.model_file)})
            self.assertIn("not compatible", str(ctx.exception))
            self.assertEqual(self.app.config.section("strata")["model_path"], "")


if __name__ == "__main__":
    unittest.main()
