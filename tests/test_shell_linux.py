from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "shell" / "linux" / "tlh_strata_shell.py"
spec = importlib.util.spec_from_file_location("tlh_strata_linux_shell", SHELL)
shell = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(shell)


class LinuxShellUrlPolicyTests(unittest.TestCase):
    def test_only_loopback_app_port_is_allowed_inside_webview(self) -> None:
        for url in (
            "http://127.0.0.1:8097/",
            "http://127.0.0.1:8097/assets/app.js?v=1",
            "http://localhost:8097/",
            "http://[::1]:8097/",
            "about:blank",
        ):
            self.assertEqual(shell.uri_action(url), "allow", url)

    def test_external_links_go_to_desktop_browser(self) -> None:
        for url in ("https://example.com/a", "http://example.com/", "https://github.com/Niko1221/Strata",
                    # Valid http(s) links outside the app origin go to the browser, never into WebView.
                    "https://127.0.0.1:8098/", "http://127.0.0.1:80/", "http://localhost.evil.example:8097/",
                    "http://127.0.0.1@evil.example:8097/", "http://user:pass@127.0.0.1:8097/"):
            self.assertEqual(shell.uri_action(url), "external", url)

    def test_other_schemes_and_malformed_urls_are_blocked(self) -> None:
        for url in (
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:text/html,hi",
            "blob:http://127.0.0.1:8097/x",
            "http://127.0.0.1:8097.evil.example/",
            "http://127.0.0.1:8097\n@evil.example/",
            "//127.0.0.1:8097/",
            "http://127.0.0.1:8097\\@evil.example/",
            "",
        ):
            self.assertEqual(shell.uri_action(url), "block", url)

    def test_no_proxy_includes_loopback(self) -> None:
        no_proxy = shell.os.environ.get("NO_PROXY", "").split(",")
        for host in ("127.0.0.1", "localhost", "::1"):
            self.assertIn(host, no_proxy)

    def test_shell_defaults_match_backend(self) -> None:
        self.assertEqual(shell.PORT, 8097)
        self.assertEqual(shell.BASE_URL, "http://127.0.0.1:8097/")
        self.assertEqual(shell.VERSION, "0.0.3")
        self.assertTrue(shell.WMCLASS == "tlh-strata")


if __name__ == "__main__":
    unittest.main()
