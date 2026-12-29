"""aside-job-scraper 단위·통합 테스트 (표준 라이브러리 전용)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

REPO_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_DIR / "job_collector.py"

sys.path.insert(0, str(REPO_DIR))
import job_collector as jc  # noqa: E402


class JobCollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.config_path = self.tmp / "sites.json"
        self.state_dir = self.tmp / "state"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, *args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--config", str(self.config_path), "--state-dir", str(self.state_dir), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )

    def test_example_presets_empty_and_clean(self) -> None:
        data = jc.load_json(REPO_DIR / "sites.example.json")
        self.assertEqual(data["sites"], [])
        self.assertEqual(data["settings"]["aside_cli"], "")
        self.assertEqual(data["settings"]["aside_account"], "")

    def test_license_and_spdx_headers(self) -> None:
        license_text = (REPO_DIR / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", license_text)
        self.assertIn("Version 3, 19 November 2007", license_text)
        self.assertIn("SPDX-License-Identifier: AGPL-3.0-or-later", (REPO_DIR / "job_collector.py").read_text(encoding="utf-8"))
        self.assertIn("SPDX-License-Identifier: AGPL-3.0-or-later", (REPO_DIR / "templates" / "extract_jobs.js").read_text(encoding="utf-8"))

    def test_example_filter_prompt_matches_renderer(self) -> None:
        example_profile = jc.normalize_profile(jc.load_json(REPO_DIR / "profile.example.json"))
        rendered = jc.render_filter_prompt_from_profile(example_profile)
        prompt_file = REPO_DIR / "filter_prompt.example.md"
        self.assertTrue(prompt_file.exists(), "filter_prompt.example.md가 존재해야 합니다.")
        self.assertEqual(prompt_file.read_text(encoding="utf-8"), rendered)

    def test_setup_non_interactive_and_no_overwrite_without_force(self) -> None:
        res = self._run_cli("setup", "--non-interactive")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(self.config_path.exists())
        self.assertTrue((self.tmp / "profile.json").exists())
        self.assertTrue((self.tmp / "filter_prompt.md").exists())

        res2 = self._run_cli("setup", "--non-interactive")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        payload = json.loads(res2.stdout)
        self.assertEqual(payload["created"], [])
        self.assertEqual(len(payload["skipped"]), 3)

    def test_profile_set_updates_prompt_and_expands_query_urls(self) -> None:
        self.assertEqual(self._run_cli("setup", "--non-interactive").returncode, 0)
        self.assertEqual(
            self._run_cli(
                "add",
                "--id",
                "example-board",
                "--name",
                "예시 채용 게시판",
                "--url",
                "https://careers.example.com/jobs",
                "--link-filter",
                "/jobs/",
            ).returncode,
            0,
        )
        self.assertEqual(
            self._run_cli(
                "add",
                "--id",
                "example-search-a",
                "--name",
                "예시 검색 A",
                "--url-template",
                "https://jobs-a.example.com/search?keyword={query}",
                "--default-query",
                "신입",
                "--max-queries",
                "3",
            ).returncode,
            0,
        )
        self.assertEqual(
            self._run_cli(
                "add",
                "--id",
                "example-search-b",
                "--name",
                "예시 검색 B",
                "--url-template",
                "https://jobs-b.example.com/search?q={query}",
                "--default-query",
                "신입",
                "--max-queries",
                "2",
            ).returncode,
            0,
        )

        res = self._run_cli(
            "profile",
            "set",
            "--name",
            "마케팅 신입 테스트",
            "--roles",
            "퍼포먼스 마케팅,콘텐츠 기획",
            "--experience",
            "신입,인턴",
            "--employment",
            "정규직,채용연계형 인턴",
            "--industries",
            "이커머스,IT",
            "--skills",
            "GA4,SQL",
            "--preferred-locations",
            "서울 강남",
            "--conditional-locations",
            "성남 분당",
            "--excluded-locations",
            "해외",
            "--keywords",
            "퍼포먼스 마케팅 신입,콘텐츠 마케터 인턴",
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        prompt_text = (self.tmp / "filter_prompt.md").read_text(encoding="utf-8")
        for expected in (
            "마케팅 신입 테스트",
            "퍼포먼스 마케팅, 콘텐츠 기획",
            "신입, 인턴",
            "정규직, 채용연계형 인턴",
            "GA4, SQL",
            "서울 강남",
            "성남 분당",
            "해외",
            "[그룹 A]",
            "[그룹 B]",
        ):
            self.assertIn(expected, prompt_text)

        js_dir = self.tmp / "js"
        res_js = self._run_cli("render-js", "--out-dir", str(js_dir))
        self.assertEqual(res_js.returncode, 0, res_js.stderr)
        batches = json.loads(res_js.stdout)["batches"]
        all_urls = [u for b in batches for u in b["urls"]]
        all_ids = [sid for b in batches for sid in b["site_ids"]]

        q1 = urllib.parse.quote_plus("퍼포먼스 마케팅 신입")
        q2 = urllib.parse.quote_plus("콘텐츠 마케터 인턴")
        self.assertTrue(any(f"keyword={q1}" in u for u in all_urls))
        self.assertTrue(any(f"keyword={q2}" in u for u in all_urls))
        self.assertTrue(any(f"q={q2}" in u for u in all_urls))
        # 일반 1 + 검색A 2 + 검색B 2 = 5 타겟
        self.assertEqual(len(all_urls), 5)
        self.assertIn("example-search-a--q1", all_ids)
        self.assertIn("example-search-a--q2", all_ids)
        batch1_js = (js_dir / "extract_batch_1.js").read_text(encoding="utf-8")
        self.assertIn("await (async () => {", batch1_js)

    def test_site_add_disable_enable_remove_and_empty_presets(self) -> None:
        self.assertEqual(self._run_cli("setup", "--non-interactive").returncode, 0)

        res_add = self._run_cli(
            "add",
            "--id",
            "custom-board",
            "--name",
            "커스텀 게시판",
            "--url",
            "https://careers.example.com/list",
            "--category",
            "자사채용",
        )
        self.assertEqual(res_add.returncode, 0, res_add.stderr)

        res_tpl = self._run_cli(
            "add",
            "--id",
            "custom-search",
            "--name",
            "커스텀 검색",
            "--url-template",
            "https://jobs.example.com/search?q={query}",
            "--default-query",
            "신입",
            "--max-queries",
            "2",
        )
        self.assertEqual(res_tpl.returncode, 0, res_tpl.stderr)

        self.assertEqual(self._run_cli("disable", "--id", "custom-board").returncode, 0)
        sites_after_dis = json.loads(self._run_cli("list").stdout)["sites"]
        board = next(s for s in sites_after_dis if s["id"] == "custom-board")
        self.assertFalse(board["enabled"])

        self.assertEqual(self._run_cli("enable", "--id", "custom-board").returncode, 0)
        sites_after_en = json.loads(self._run_cli("list").stdout)["sites"]
        board = next(s for s in sites_after_en if s["id"] == "custom-board")
        self.assertTrue(board["enabled"])

        self.assertEqual(self._run_cli("remove", "--id", "custom-board").returncode, 0)
        sites_after_rm = json.loads(self._run_cli("list").stdout)["sites"]
        self.assertFalse(any(s["id"] == "custom-board" for s in sites_after_rm))

        res_pre = self._run_cli("presets")
        self.assertEqual(res_pre.returncode, 0, res_pre.stderr)
        pre_out = json.loads(res_pre.stdout)
        self.assertEqual(pre_out["total"], 0)
        self.assertEqual(pre_out["presets"], [])
        self.assertIn("message", pre_out)

    def test_ingest_dedup_calendar_and_summarize_fallback(self) -> None:
        self.assertEqual(self._run_cli("setup", "--non-interactive").returncode, 0)
        cal_path = self.tmp / "calendar_jobs.json"
        jc.save_json(
            cal_path,
            {
                "jobs": [
                    {
                        "event_id": "evt1",
                        "company": "예시기업",
                        "title": "백엔드 신입",
                        "deadline": "2027-01-31",
                        "url": "https://careers.example.com/jobs/cal-skip",
                    }
                ]
            },
        )

        raw_file = self.tmp / "raw.txt"
        sample_items = [
            {
                "id": "example-board",
                "name": "예시 채용 게시판",
                "category": "자사채용",
                "url": "https://careers.example.com/jobs",
                "finalUrl": "https://careers.example.com/jobs",
                "title": "Example Careers",
                "text": "신입 백엔드 채용 공고 목록입니다. 충분히 긴 본문 텍스트로 정상 추출 상태로 분류됩니다.",
                "links": [
                    {"text": "신규 공고 A", "href": "https://careers.example.com/jobs/1"},
                    {"text": "캘린더 중복 공고", "href": "https://careers.example.com/jobs/cal-skip"},
                ],
                "iframeUrls": [],
                "status": "extracted",
                "reason": "",
                "error": "",
            }
        ]
        raw_file.write_text(
            f"{jc.JSON_START_MARKER}\n{json.dumps(sample_items, ensure_ascii=False)}\n{jc.JSON_END_MARKER}\n",
            encoding="utf-8",
        )

        res1 = self._run_cli("ingest", "--file", str(raw_file))
        self.assertEqual(res1.returncode, 0, res1.stderr)
        out1 = json.loads(res1.stdout)
        self.assertEqual(out1["summary"]["new_links"], 1)
        self.assertEqual(out1["summary"]["calendar_skipped_links"], 1)

        res2 = self._run_cli("ingest", "--file", str(raw_file))
        self.assertEqual(res2.returncode, 0, res2.stderr)
        out2 = json.loads(res2.stdout)
        self.assertEqual(out2["summary"]["new_links"], 0)

        clean_env = {"OPENAI_API_KEY": "", "LLM_API_KEY": "", "GEMINI_API_KEY": "", "NVIDIA_API_KEY": ""}
        res_sum = self._run_cli("summarize", env_extra=clean_env)
        self.assertEqual(res_sum.returncode, 0, res_sum.stderr)
        sum_out = json.loads(res_sum.stdout)
        self.assertFalse(sum_out["used_llm"])
        self.assertTrue(Path(sum_out["briefing_file"]).exists())

    def test_check_and_import_legacy_and_cli_env_override(self) -> None:
        self.assertEqual(self._run_cli("setup", "--non-interactive").returncode, 0)
        res_chk = self._run_cli("check", env_extra={"ASIDE_ACCOUNT": "work-acc", "OPENAI_API_KEY": "", "LLM_API_KEY": "", "GEMINI_API_KEY": "", "NVIDIA_API_KEY": ""})
        self.assertEqual(res_chk.returncode, 0, res_chk.stderr)
        chk = json.loads(res_chk.stdout)
        self.assertTrue(chk["config_valid"])
        self.assertTrue(chk["profile_exists"])
        self.assertTrue(chk["filter_prompt_exists"])
        self.assertEqual(chk["aside_account"], "work-acc")
        self.assertFalse(chk["llm_ready"])

        legacy_dir = self.tmp / "legacy"
        legacy_dir.mkdir()
        (legacy_dir / "calendar_jobs.json").write_text('{"jobs": []}', encoding="utf-8")
        res_imp = self._run_cli("import-legacy", "--from", str(legacy_dir))
        self.assertEqual(res_imp.returncode, 0, res_imp.stderr)
        self.assertTrue((self.tmp / "calendar_jobs.json").exists())

    def test_resolve_aside_cli_uses_env_and_which(self) -> None:
        with mock.patch.dict(os.environ, {"ASIDE_CLI": "/custom/aside"}, clear=False):
            self.assertEqual(jc.resolve_aside_cli({"aside_cli": "/cfg/aside"}), str(Path("/custom/aside")))
        with mock.patch.dict(os.environ, {"ASIDE_CLI": ""}, clear=False):
            with mock.patch("shutil.which", return_value="/usr/bin/aside"):
                self.assertEqual(jc.resolve_aside_cli({"aside_cli": ""}), "/usr/bin/aside")

    def test_resolve_llm_config_supports_gemini_api(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "", "LLM_API_KEY": "", "GEMINI_API_KEY": "test-gem-key", "NVIDIA_API_KEY": ""},
            clear=False,
        ):
            auto = jc._resolve_llm_config({"llm_provider": "openai_compatible", "llm_base_url": "", "llm_model": "gpt-4o-mini"})
            self.assertIsNotNone(auto)
            self.assertEqual(auto[0], jc.GEMINI_OPENAI_CHAT_URL)
            self.assertEqual(auto[1], "test-gem-key")
            self.assertEqual(auto[2], jc.DEFAULT_GEMINI_MODEL)

            explicit = jc._resolve_llm_config({"llm_provider": "gemini", "llm_model": "gpt-4o-mini"})
            self.assertIsNotNone(explicit)
            self.assertEqual(explicit[0], jc.GEMINI_OPENAI_CHAT_URL)
            self.assertEqual(explicit[1], "test-gem-key")
            self.assertEqual(explicit[2], jc.DEFAULT_GEMINI_MODEL)

    def test_extract_template_skips_chrome_when_no_regex(self) -> None:
        js = (REPO_DIR / "templates" / "extract_jobs.js").read_text(encoding="utf-8")
        self.assertIn('closest("header, nav, footer")', js)


if __name__ == "__main__":
    unittest.main()
