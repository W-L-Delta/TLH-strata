from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tlh_strata.app import App, make_server
from tlh_strata.store import ConversationStore
from tlh_strata.workspaces import (
    WorkspaceError,
    clean_root,
    folder_name,
    is_under_root,
    list_filesystem,
)


class WorkspaceHelperTests(unittest.TestCase):
    def test_folder_names_are_one_safe_component(self) -> None:
        self.assertEqual(folder_name("  研究 / AI  "), "研究 _ AI")
        self.assertEqual(folder_name('a:b*c?d"e<f>g|h'), "a_b_c_d_e_f_g_h")
        self.assertEqual(folder_name("CON"), "_CON")
        self.assertEqual(folder_name("... "), "工作区")
        self.assertEqual(folder_name("", "默认工作区"), "默认工作区")
        self.assertLessEqual(len(folder_name("x" * 200)), 80)
        for bad in ("..", ".", "", "   "):
            name = folder_name(bad)
            self.assertTrue(name and name not in (".", ".."))
            self.assertNotIn("/", name)
            self.assertNotIn("\\", name)

    def test_root_must_be_an_absolute_non_root_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "工作区根"
            self.assertEqual(clean_root(str(root)), str(root.resolve()))
            anchor = Path(tmp).anchor
            with self.assertRaises(WorkspaceError):
                clean_root(anchor)
            with self.assertRaises(WorkspaceError):
                clean_root("relative/folder")
            with self.assertRaises(WorkspaceError):
                clean_root("")
            file_path = Path(tmp) / "file.txt"
            file_path.write_text("x", encoding="utf-8")
            with self.assertRaises(WorkspaceError):
                clean_root(str(file_path))

    def test_under_root_uses_component_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            self.assertTrue(is_under_root(str(root / "child"), str(root)))
            self.assertTrue(is_under_root(str(root), str(root)))
            self.assertFalse(is_under_root(str(Path(tmp) / "root-other"), str(root)))
            self.assertFalse(is_under_root("", str(root)))

    def test_directory_browser_lists_directories_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "beta").mkdir()
            (base / "Alpha").mkdir()
            (base / "note.txt").write_text("secret", encoding="utf-8")
            out = list_filesystem(str(base))
            self.assertEqual(out["path"], str(base))
            self.assertEqual([e["name"] for e in out["entries"]], ["Alpha", "beta"])
            self.assertTrue(all(e["dir"] for e in out["entries"]))
            roots = list_filesystem("")
            self.assertEqual(roots["path"], "")
            self.assertTrue(roots["roots"])
            with self.assertRaises(WorkspaceError):
                list_filesystem("not-absolute")
            with self.assertRaises(WorkspaceError):
                list_filesystem(str(base / "missing"))


class WorkspaceStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.data = self.base / "app-data"
        self.data.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _v1_file(self) -> None:
        payload = {
            "version": 1,
            "conversations": [
                {"id": "old-a", "title": "旧会话 A", "created": 1, "updated": 2,
                 "messages": [{"id": "m1", "role": "user", "content": "保留我"}]},
                {"id": "old-b", "title": "旧会话 B", "created": 1, "updated": 1, "messages": []},
            ],
        }
        (self.data / "conversations.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def test_first_use_root_creates_default_and_adopts_v1_conversations(self) -> None:
        self._v1_file()
        store = ConversationStore(self.data)
        self.assertEqual(store.root_workspace, "")
        self.assertEqual(store.list_workspaces(), [])
        self.assertEqual({c["workspace_id"] for c in store.list_summaries()}, {""})

        root = self.base / "strata-root"
        result = store.set_root_workspace(str(root))
        self.assertTrue(result["changed"])
        self.assertEqual(result["assigned_unfiled"], 2)
        ws = result["workspace"]
        self.assertEqual(ws["name"], "默认工作区")
        self.assertEqual(ws["conversation_count"], 2)
        self.assertTrue(Path(ws["folder"]).is_dir())
        self.assertEqual(Path(ws["folder"]).parent, root.resolve())
        self.assertEqual(Path(ws["folder"]).name, "默认工作区")
        self.assertEqual(store.root_workspace, str(root.resolve()))
        self.assertTrue(all(c["workspace_id"] == ws["id"] for c in store.list_summaries()))
        self.assertEqual(len(store.list_summaries(ws["id"])), 2)
        # Message content and ids survive the file-format upgrade untouched.
        self.assertEqual(store.get("old-a")["messages"][0]["content"], "保留我")
        saved = json.loads((self.data / "conversations.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 2)
        self.assertEqual(saved["root_workspace"], str(root.resolve()))
        self.assertEqual(saved["workspaces"][0]["folder"], ws["folder"])

        reloaded = ConversationStore(self.data)
        self.assertEqual(reloaded.root_workspace, str(root.resolve()))
        self.assertEqual(reloaded.list_workspaces()[0]["id"], ws["id"])
        self.assertEqual(reloaded.list_workspaces()[0]["conversation_count"], 2)
        # Choosing the same root again is idempotent and creates no second default.
        again = reloaded.set_root_workspace(str(root))
        self.assertFalse(again["changed"])
        self.assertIsNone(again["workspace"])
        self.assertEqual(len(reloaded.list_workspaces()), 1)

    def test_create_renames_folder_unique_and_conversation_membership(self) -> None:
        root = self.base / "total"
        store = ConversationStore(self.data)
        with self.assertRaises(WorkspaceError):
            store.create_workspace("太早了")
        store.set_root_workspace(str(root))
        w = store.create_workspace("研究/AI")
        self.assertEqual(w["name"], "研究/AI")
        self.assertTrue(Path(w["folder"]).is_dir())
        self.assertEqual(Path(w["folder"]).name, "研究_AI")
        self.assertEqual(Path(w["folder"]).parent, root.resolve())

        w2 = store.create_workspace("研究/AI")
        self.assertEqual(Path(w2["folder"]).name, "研究_AI-2")
        self.assertNotEqual(w["id"], w2["id"])
        w3 = store.create_workspace("研究_AI")  # collision with the sanitized first name
        self.assertEqual(Path(w3["folder"]).name, "研究_AI-3")

        before = store.list_workspaces()[0]
        original_folder = w["folder"]
        renamed = store.rename_workspace(w["id"], "  新名字  ")
        self.assertEqual(renamed["name"], "新名字")
        self.assertEqual(renamed["folder"], original_folder)

        c1 = store.create("属于研究", workspace_id=w["id"])
        c2 = store.create("属于默认", workspace_id=before["id"])
        self.assertEqual(c1["workspace_id"], w["id"])
        self.assertEqual(c2["workspace_id"], before["id"])
        self.assertEqual([c["id"] for c in store.list_summaries(w["id"])], [c1["id"]])
        self.assertEqual({c["id"] for c in store.list_summaries()}, {c1["id"], c2["id"]})
        with self.assertRaises(WorkspaceError):
            store.create("坏目标", workspace_id="w-does-not-exist")
        reloaded = ConversationStore(self.data)
        self.assertEqual({c["id"] for c in reloaded.list_summaries(w["id"])}, {c1["id"]})
        for bad in ("", "   ", "x" * 41):
            with self.assertRaises(WorkspaceError):
                store.create_workspace(bad)
            with self.assertRaises(WorkspaceError):
                store.rename_workspace(w["id"], bad)

    def test_delete_removes_records_but_keeps_disk_folder_and_other_workspaces(self) -> None:
        root = self.base / "total"
        store = ConversationStore(self.data)
        store.set_root_workspace(str(root))
        default = store.list_workspaces()[0]
        extra = store.create_workspace("临时")
        doomed = store.create("要删除的会话", workspace_id=extra["id"])
        keeper = store.create("保留", workspace_id=default["id"])
        folder = Path(extra["folder"])
        self.assertEqual(store.delete_workspace(extra["id"]), 1)
        self.assertTrue(folder.is_dir(), "deleting workspace metadata must not delete user files")
        self.assertIsNone(store.get(doomed["id"]))
        self.assertIsNotNone(store.get(keeper["id"]))
        self.assertEqual([w["id"] for w in store.list_workspaces()], [default["id"]])
        with self.assertRaises(WorkspaceError):
            store.delete_workspace(default["id"])  # always keep one workspace
        self.assertEqual(len(ConversationStore(self.data).list_workspaces()), 1)

    def test_changing_root_keeps_existing_workspaces_as_legacy(self) -> None:
        root1 = self.base / "root-one"
        root2 = self.base / "root-two"
        store = ConversationStore(self.data)
        store.set_root_workspace(str(root1))
        default = store.list_workspaces()[0]
        self.assertFalse(default["legacy"])
        conversation = store.create("留在旧路径", workspace_id=default["id"])
        result = store.set_root_workspace(str(root2))
        self.assertTrue(result["changed"])
        self.assertIsNone(result["workspace"])  # existing workspaces are never auto-moved or duplicated
        old = store.list_workspaces()[0]
        self.assertTrue(old["legacy"])
        self.assertEqual(old["folder"], default["folder"])
        self.assertTrue(Path(default["folder"]).is_dir())
        self.assertEqual(store.get(conversation["id"])["workspace_id"], default["id"])
        new = store.create_workspace("新根下的工作区")
        self.assertFalse(new["legacy"])
        self.assertEqual(Path(new["folder"]).parent, root2.resolve())
        self.assertTrue(is_under_root(new["folder"], str(root2)))
        self.assertTrue(store.list_workspaces()[0]["legacy"])


class WorkspaceAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.app = App(self.base / "data")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_state_reports_onboarding_and_routes(self) -> None:
        state = self.app.state()
        self.assertTrue(state["onboarding_required"])
        self.assertEqual(state["root_workspace"], "")
        self.assertEqual(state["workspaces"], [])
        self.assertEqual(state["unfiled_conversations"], 0)
        root = self.base / "总工作区"
        result = self.app.set_root_workspace({"path": str(root)})
        self.assertTrue(result["ok"])
        self.assertFalse(result["state"]["onboarding_required"])
        self.assertEqual(len(result["state"]["workspaces"]), 1)
        self.assertEqual(result["state"]["workspaces"][0]["name"], "默认工作区")
        created = self.app.create_workspace({"name": "写作"})
        ws = created["workspace"]
        self.assertEqual(ws["name"], "写作")
        self.assertTrue(Path(ws["folder"]).is_dir())
        renamed = self.app.rename_workspace({"id": ws["id"], "name": "长文写作"})
        self.assertEqual(renamed["workspace"]["name"], "长文写作")
        with self.assertRaises(WorkspaceError):
            self.app.rename_workspace({"id": "missing", "name": "x"})
        # Neither old nor nonexistent workspace can silently create data.
        with self.assertRaises(WorkspaceError):
            self.app.create_workspace({"name": ""})
        with self.assertRaises(WorkspaceError):
            self.app.set_root_workspace({"path": "relative"})

    def test_active_workspace_cannot_be_deleted(self) -> None:
        self.app.set_root_workspace({"path": str(self.base / "root")})
        default = self.app.state()["workspaces"][0]
        extra = self.app.create_workspace({"name": "忙碌"})["workspace"]
        conv = self.app.store.create("streaming", workspace_id=extra["id"])
        self.assertTrue(self.app._claim(conv["id"]))
        try:
            with self.assertRaises(WorkspaceError) as ctx:
                self.app.delete_workspace({"id": extra["id"]})
            self.assertEqual(type(ctx.exception).__name__, "WorkspaceBusy")
            self.assertIsNotNone(self.app.store.get(conv["id"]))
        finally:
            self.app._release(conv["id"])
        self.assertEqual(self.app.delete_workspace({"id": extra["id"]})["removed_conversations"], 1)
        self.assertEqual(len(self.app.state()["workspaces"]), 1)
        self.assertEqual(self.app.state()["workspaces"][0]["id"], default["id"])

    def test_http_routes_and_static_onboarding_shell(self) -> None:
        server = make_server("127.0.0.1", 0, self.base / "web-data")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        base = "http://127.0.0.1:%d" % server.server_address[1]
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def request(path, payload=None):
            data = None if payload is None else json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
            try:
                with opener.open(req, timeout=5) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                try:
                    return exc.code, json.loads(exc.read().decode("utf-8"))
                finally:
                    exc.close()

        try:
            status, state = request("/api/state")
            self.assertEqual(status, 200)
            self.assertTrue(state["onboarding_required"])
            browse_dir = self.base / "browse-me"
            (browse_dir / "子目录").mkdir(parents=True)
            (browse_dir / "文件.txt").write_text("not listed", encoding="utf-8")
            status, listing = request("/api/fs?path=" + urllib.parse.quote(str(browse_dir), safe=""))
            self.assertEqual(status, 200)
            self.assertEqual(listing["path"], str(browse_dir.resolve()))
            self.assertEqual([e["name"] for e in listing["entries"]], ["子目录"])
            self.assertTrue(all(e["dir"] for e in listing["entries"]))
            root = self.base / "http-root"
            status, created = request("/api/workspaces/root", {"path": str(root)})
            self.assertEqual(status, 200)
            self.assertFalse(created["state"]["onboarding_required"])
            self.assertEqual(created["workspace"]["name"], "默认工作区")
            status, made = request("/api/workspaces/new", {"name": "接口测试"})
            self.assertEqual(status, 200)
            self.assertTrue(Path(made["workspace"]["folder"]).is_dir())
            status, bad = request("/api/workspaces/new", {"name": ""})
            self.assertEqual(status, 400)
            self.assertFalse(bad["ok"])
            status, renamed = request("/api/workspaces/rename", {"id": made["workspace"]["id"], "name": "接口改名"})
            self.assertEqual(status, 200)
            self.assertEqual(renamed["workspace"]["name"], "接口改名")
            with opener.open(base + "/", timeout=5) as resp:
                html = resp.read().decode("utf-8")
            for marker in ('id="onboardingMask"', 'id="btnChooseRoot"', 'id="newWorkspace"', 'id="wsList"', 'id="settingsRootPath"', 'id="pickerMask"'):
                self.assertIn(marker, html)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
