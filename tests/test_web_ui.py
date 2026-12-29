"""aside-job-scraper 로컬 웹 설정 UI 테스트 (표준 라이브러리 전용)."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR))

import web_ui  # noqa: E402


class WebUITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.config_path = self.tmp / "sites.json"
        self.state_dir = self.tmp / "state"
        self.server, self.csrf = web_ui.create_server(self.config_path, self.state_dir, host="127.0.0.1", port=0)
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self._tmp.cleanup()

    def _get(self, path: str) -> tuple[int, str]:
        with self.opener.open(f"{self.base_url}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post(self, path: str, payload: dict, token: str | None = None) -> tuple[int, dict]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-CSRF-Token"] = token
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method="POST")
        try:
            with self.opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_index_and_state_endpoints(self) -> None:
        status, html_text = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("aside-job-scraper 설정 화면", html_text)
        self.assertIn(self.csrf, html_text)
        self.assertIn("{query}", html_text)

        st_code, st_raw = self._get("/api/state")
        self.assertEqual(st_code, 200)
        state = json.loads(st_raw)
        self.assertEqual(state["sites"], [])
        self.assertIn("profile", state)
        self.assertIn("filter_prompt", state)
        self.assertIn("check", state)

    def test_csrf_protection_and_profile_save(self) -> None:
        code_bad, _ = self._post("/api/profile", {"profile_name": "테스트"}, token=None)
        self.assertEqual(code_bad, 403)

        code_wrong, _ = self._post("/api/profile", {"profile_name": "테스트"}, token="wrong-token")
        self.assertEqual(code_wrong, 403)

        code_ok, body = self._post(
            "/api/profile",
            {
                "profile_name": "웹 UI 신입 테스트",
                "experience_levels": ["신입", "인턴"],
                "employment_types": ["정규직", "채용연계형 인턴"],
                "target_roles": ["프론트엔드 개발"],
                "primary_industries": ["IT/플랫폼"],
                "secondary_roles": ["서비스 기획"],
                "secondary_industries": ["스타트업"],
                "skills_and_certs": ["TypeScript", "React"],
                "locations": {"preferred": ["서울"], "conditional": ["수원"], "excluded": ["해외"]},
                "search_keywords": ["프론트엔드 신입"],
                "exclude_rules": ["경력직 전용 공고"],
                "extra_notes": "메모 테스트",
            },
            token=self.csrf,
        )
        self.assertEqual(code_ok, 200, body)
        self.assertTrue(self.config_path.exists())
        self.assertTrue((self.tmp / "profile.json").exists())
        self.assertTrue((self.tmp / "filter_prompt.md").exists())
        prompt_text = (self.tmp / "filter_prompt.md").read_text(encoding="utf-8")
        self.assertIn("웹 UI 신입 테스트", prompt_text)
        self.assertIn("TypeScript, React", prompt_text)

    def test_site_add_toggle_delete_flow(self) -> None:
        c1, b1 = self._post(
            "/api/sites/add",
            {"name": "예시 게시판", "url": "https://careers.example.com/jobs", "category": "자사채용"},
            token=self.csrf,
        )
        self.assertEqual(c1, 200, b1)
        sid1 = b1["site"]["id"]
        self.assertEqual(b1["site"]["url"], "https://careers.example.com/jobs")
        self.assertNotIn("url_template", b1["site"])

        c2, b2 = self._post(
            "/api/sites/add",
            {"name": "예시 검색", "url": "https://jobs.example.com/search?q={query}", "max_queries": 2},
            token=self.csrf,
        )
        self.assertEqual(c2, 200, b2)
        sid2 = b2["site"]["id"]
        self.assertEqual(b2["site"]["url_template"], "https://jobs.example.com/search?q={query}")
        self.assertEqual(b2["site"]["max_queries"], 2)

        ct, bt = self._post("/api/sites/toggle", {"id": sid1, "enabled": False}, token=self.csrf)
        self.assertEqual(ct, 200, bt)
        self.assertFalse(bt["enabled"])

        cd, bd = self._post("/api/sites/delete", {"id": sid2}, token=self.csrf)
        self.assertEqual(cd, 200, bd)

        _, st_raw = self._get("/api/state")
        sites = json.loads(st_raw)["sites"]
        self.assertEqual(len(sites), 1)
        self.assertEqual(sites[0]["id"], sid1)
        self.assertFalse(sites[0]["enabled"])


if __name__ == "__main__":
    unittest.main()
