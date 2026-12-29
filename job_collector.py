#!/usr/bin/env python3
# Copyright (C) 2026 Habe
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aside 기반 범용 채용공고 자동수집기 (Python 표준 라이브러리 전용).

Antigravity / Hermes / OpenClaw / Claude Code / Codex(ChatGPT) / 일반 터미널이
동일한 설정(`sites.json`, `profile.json`, `filter_prompt.md`)과 중복 제거 상태
(`state/seen_jobs.json`)를 공유하며 수집·중복제거·요약·알림을 수행합니다.

배포용 예시(`*.example.*`)와 개인 설정 파일(`sites.json`, `profile.json`,
`filter_prompt.md`, `calendar_jobs.json`, `state/`, `output/`)은 `.gitignore`로
완전히 분리되어 있습니다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_HOME = Path(os.environ["ASIDE_JOB_SCRAPER_HOME"]).expanduser().resolve() if os.environ.get("ASIDE_JOB_SCRAPER_HOME", "").strip() else SCRIPT_DIR

DEFAULT_CONFIG_PATH = BASE_HOME / "sites.json"
DEFAULT_STATE_DIR = BASE_HOME / "state"
DEFAULT_TEMPLATE_PATH = SCRIPT_DIR / "templates" / "extract_jobs.js"
EXAMPLE_SITES_PATH = SCRIPT_DIR / "sites.example.json"
EXAMPLE_PROFILE_PATH = SCRIPT_DIR / "profile.example.json"

JSON_START_MARKER = "___JOB_SCRAPER_JSON_START___"
JSON_END_MARKER = "___JOB_SCRAPER_JSON_END___"

DEFAULT_OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
GEMINI_OPENAI_CHAT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
NVIDIA_NIM_CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

DEFAULT_CONFIG: dict[str, Any] = {
    "settings": {
        "aside_cli": "",
        "aside_account": "",
        "batch_size": 2,
        "wait_ms": 2500,
        "max_text_chars": 4000,
        "max_links": 50,
        "output_dir": "output",
        "obsidian_export_dir": "",
        "profile_file": "profile.json",
        "filter_prompt_file": "filter_prompt.md",
        "calendar_jobs_file": "calendar_jobs.json",
        "calendar_ics_url": "",
        "llm_provider": "openai_compatible",
        "llm_base_url": "",
        "llm_api_key_env": "OPENAI_API_KEY",
        "llm_model": "gpt-4o-mini",
        "notification": {
            "enabled": False,
            "provider": "ntfy",
            "ntfy_topic": "",
            "telegram_bot_token_env": "TELEGRAM_BOT_TOKEN",
            "telegram_chat_id": "",
            "discord_webhook_url": "",
        },
    },
    "keywords": {
        "include": [],
        "exclude": [],
    },
    "sites": [],
}

DEFAULT_PROFILE: dict[str, Any] = {
    "profile_name": "기본 구직 프로필",
    "experience_levels": ["신입", "인턴", "경력 무관"],
    "employment_types": ["정규직", "채용연계형 인턴", "체험형 인턴", "계약직"],
    "target_roles": ["백엔드 개발", "데이터 분석"],
    "primary_industries": ["IT/플랫폼", "소프트웨어", "스타트업"],
    "secondary_roles": ["서비스 기획", "PM/PO", "BI/리서치"],
    "secondary_industries": ["핀테크", "커머스", "일반 기업"],
    "skills_and_certs": ["Python", "SQL", "Git"],
    "locations": {
        "preferred": ["서울 전체", "판교/분당"],
        "conditional": ["인천", "수원/용인"],
        "excluded": ["비수도권"],
    },
    "search_keywords": ["백엔드 신입", "데이터 분석 신입"],
    "exclude_rules": [
        "경력직 전용 공고(단, '신입/경력', '경력 무관', '신입 지원 가능' 명시 공고는 포함)",
        "비전문 단순노무(조리, 미화, 시설관리, 경비, 운전, 단순 배달 등)",
        "영업 위촉직·프리랜서·수수료제·아웃바운드 콜센터(TM)",
        "일반 지원이 불가능한 제한 전형(특정 대상 전용 공고 등)",
    ],
    "extra_notes": "",
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp_path.replace(path)


def parse_csv_list(raw: str | None) -> list[str]:
    if raw is None:
        return []
    parts = [p.strip() for p in re.split(r"[,;\n]+", raw)]
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out


def merge_settings(config: dict[str, Any]) -> dict[str, Any]:
    settings = dict(DEFAULT_CONFIG["settings"])
    user_settings = config.get("settings") if isinstance(config.get("settings"), dict) else {}
    for k, v in user_settings.items():
        if k == "notification" and isinstance(v, dict):
            notif = dict(DEFAULT_CONFIG["settings"]["notification"])
            notif.update(v)
            settings["notification"] = notif
        else:
            settings[k] = v
    if "notification" not in settings or not isinstance(settings["notification"], dict):
        settings["notification"] = dict(DEFAULT_CONFIG["settings"]["notification"])
    return settings


def load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(
            f"설정 파일을 찾을 수 없습니다: {config_path}\n"
            "먼저 `python job_collector.py setup` (또는 `--non-interactive`)를 실행해 주세요."
        )
    data = load_json(config_path)
    if not isinstance(data, dict):
        raise ValueError(f"설정 파일 형식이 올바르지 않습니다(JSON 객체 필요): {config_path}")
    data["settings"] = merge_settings(data)
    if not isinstance(data.get("keywords"), dict):
        data["keywords"] = {"include": [], "exclude": []}
    data["keywords"].setdefault("include", [])
    data["keywords"].setdefault("exclude", [])
    if not isinstance(data.get("sites"), list):
        data["sites"] = []
    return data


def resolve_relative_path(config_path: Path, raw: str, fallback: str) -> Path:
    text = (raw or fallback).strip()
    p = Path(text).expanduser()
    if not p.is_absolute():
        p = config_path.resolve().parent / p
    return p


def resolve_output_dir(config_path: Path, settings: dict[str, Any]) -> Path:
    return resolve_relative_path(config_path, str(settings.get("output_dir") or ""), "output")


def resolve_profile_path(config_path: Path, settings: dict[str, Any]) -> Path:
    return resolve_relative_path(config_path, str(settings.get("profile_file") or ""), "profile.json")


def resolve_filter_prompt_path(config_path: Path, settings: dict[str, Any]) -> Path:
    return resolve_relative_path(config_path, str(settings.get("filter_prompt_file") or ""), "filter_prompt.md")


def resolve_calendar_jobs_path(config_path: Path, settings: dict[str, Any]) -> Path:
    return resolve_relative_path(config_path, str(settings.get("calendar_jobs_file") or ""), "calendar_jobs.json")


def resolve_aside_cli(settings: dict[str, Any]) -> str:
    """Aside CLI 실행 파일 경로를 환경변수 -> 설정 -> PATH -> OS 표준 경로 순으로 탐색합니다."""
    env_cli = os.environ.get("ASIDE_CLI", "").strip()
    if env_cli:
        return str(Path(env_cli).expanduser())

    cfg_cli = str(settings.get("aside_cli") or "").strip()
    if cfg_cli:
        return str(Path(cfg_cli).expanduser())

    for cmd_name in ("aside", "aside.exe"):
        found = shutil.which(cmd_name)
        if found:
            return found

    home = Path.home()
    candidates = [
        home / "AppData" / "Local" / "Aside" / "CLI" / "current" / "aside.exe",
        home / ".local" / "bin" / "aside",
        Path("/usr/local/bin/aside"),
        Path("/opt/homebrew/bin/aside"),
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)

    return ""


def resolve_aside_account(settings: dict[str, Any]) -> str:
    """Aside 계정 식별자(환경변수 -> 설정). 비어 있으면 CLI 기본 계정을 사용합니다."""
    env_acc = os.environ.get("ASIDE_ACCOUNT", "").strip()
    if env_acc:
        return env_acc
    return str(settings.get("aside_account") or "").strip()


def normalize_profile(raw: Any) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}

    def _str_list(val: Any, default_val: list[str]) -> list[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            return parse_csv_list(val)
        return list(default_val)

    locs_raw = data.get("locations") if isinstance(data.get("locations"), dict) else {}
    default_locs = DEFAULT_PROFILE["locations"]

    return {
        "profile_name": str(data.get("profile_name") or DEFAULT_PROFILE["profile_name"]).strip(),
        "experience_levels": _str_list(data.get("experience_levels"), DEFAULT_PROFILE["experience_levels"]),
        "employment_types": _str_list(data.get("employment_types"), DEFAULT_PROFILE["employment_types"]),
        "target_roles": _str_list(data.get("target_roles"), DEFAULT_PROFILE["target_roles"]),
        "primary_industries": _str_list(data.get("primary_industries"), DEFAULT_PROFILE["primary_industries"]),
        "secondary_roles": _str_list(data.get("secondary_roles"), DEFAULT_PROFILE["secondary_roles"]),
        "secondary_industries": _str_list(data.get("secondary_industries"), DEFAULT_PROFILE["secondary_industries"]),
        "skills_and_certs": _str_list(data.get("skills_and_certs"), DEFAULT_PROFILE["skills_and_certs"]),
        "locations": {
            "preferred": _str_list(locs_raw.get("preferred"), default_locs["preferred"]),
            "conditional": _str_list(locs_raw.get("conditional"), default_locs["conditional"]),
            "excluded": _str_list(locs_raw.get("excluded"), default_locs["excluded"]),
        },
        "search_keywords": _str_list(data.get("search_keywords"), []),
        "exclude_rules": _str_list(data.get("exclude_rules"), DEFAULT_PROFILE["exclude_rules"]),
        "extra_notes": str(data.get("extra_notes") or "").strip(),
    }


def load_profile(config_path: Path, settings: dict[str, Any]) -> dict[str, Any] | None:
    profile_path = resolve_profile_path(config_path, settings)
    if not profile_path.exists():
        return None
    raw = load_json(profile_path, default={})
    return normalize_profile(raw)


def save_profile(profile_path: Path, profile: dict[str, Any]) -> None:
    save_json(profile_path, normalize_profile(profile))


def _fmt_items(items: list[str], fallback: str = "제한 없음") -> str:
    clean = [str(x).strip() for x in items if str(x).strip()]
    return ", ".join(clean) if clean else fallback


def render_filter_prompt_from_profile(profile: dict[str, Any]) -> str:
    """profile.json 데이터를 바탕으로 AI 필터링 기준 Markdown을 자동 생성합니다."""
    p = normalize_profile(profile)
    exp_text = _fmt_items(p["experience_levels"], "무관")
    emp_text = _fmt_items(p["employment_types"], "무관")
    roles_text = _fmt_items(p["target_roles"], "지정 없음(전체 탐색)")
    pri_ind_text = _fmt_items(p["primary_industries"], "업권 제한 없음")
    sec_roles_text = _fmt_items(p["secondary_roles"], "없음")
    sec_ind_text = _fmt_items(p["secondary_industries"], "없음")
    skills_text = _fmt_items(p["skills_and_certs"], "없음")
    pref_loc = _fmt_items(p["locations"]["preferred"], "제한 없음")
    cond_loc = _fmt_items(p["locations"]["conditional"], "없음")
    excl_loc = _fmt_items(p["locations"]["excluded"], "없음")

    exclude_lines = []
    for idx, rule in enumerate(p["exclude_rules"], start=1):
        exclude_lines.append(f"{idx}. {rule}")
    next_idx = len(exclude_lines) + 1
    exclude_lines.append(
        f"{next_idx}. **지역 불일치**: 제외 지역(`{excl_loc}`) 근무지 공고 및 조건부 지역(`{cond_loc}`)의 단기 파트타임·단순 보조 공고는 제외한다. "
        f"조건부 지역(`{cond_loc}`)의 정규직·채용연계형 인턴 등 핵심 직무는 포함하되 근무지 칸에 `(원거리·통근 부담)`을 병기한다."
    )
    exclude_lines.append(
        f"{next_idx + 1}. **마감·중복**: 접수 마감일이 기준 날짜보다 이전인 공고, `seen_jobs.json`에 이미 기록된 공고, "
        "`calendar_jobs.json`에 등록된 공고(기업명 + 공고명/직무 또는 URL 일치)는 제외한다. "
        "(동일 기업이라도 명백히 다른 부서·직무·전형의 신규 공고는 포함하되 `[캘린더에 동일 기업 타 공고 등록됨]` 표기)"
    )

    lines = [
        "# 역할",
        f"너는 **`{p['profile_name']}`** 기준에 맞춰 외부 채용 사이트에서 수집된 공고 목록 중 실제로 지원할 만한 공고만 정밀하게 선별하는 채용 필터링 에이전트다.",
        "",
        "# 지원자 프로필 (매칭 기준)",
        f"- **희망 경력/포지션**: {exp_text}",
        f"- **희망 고용형태**: {emp_text}",
        f"- **핵심 희망 직무**: {roles_text}",
        f"- **보유 스킬·자격증·우대 포인트**: {skills_text}",
        "- **희망 근무지 기준**:",
        f"  - **우선 포함**: {pref_loc}",
        f"  - **조건부 포함 (지원 가치가 높을 때만 · 통근 부담 명시)**: {cond_loc}",
        f"  - **제외**: {excl_loc}",
        "",
        "# 1. 선별 대상 (반드시 2개 그룹으로 분류)",
        "",
        "## [그룹 A] 1순위 관심 업권·직무 (최우선)",
        f"- **관심 업권**: {pri_ind_text}",
        f"- **핵심 직무**: {roles_text}",
        f"- **선호 고용형태/포지션**: {emp_text} ({exp_text})",
        "",
        "## [그룹 B] 2순위 추천 공고 (연관 직무·스킬 매칭)",
        f"- **연관 업권**: {sec_ind_text}",
        f"- **연관 직무**: {sec_roles_text}",
        f"- **가산점 포인트**: `{skills_text}` 등 보유 역량·자격증과 맞닿아 있는 공고 우선 표시",
        "",
        "# 2. 필수 제외 조건 (하나라도 해당하면 즉시 탈락)",
        *exclude_lines,
        "",
        "# 3. 애매한 경우의 처리 원칙",
        "- 공고 제목만으로 경력 요건·고용형태·근무지가 불명확하면 가능한 경우 원문 URL을 2차 확인한 뒤 판별한다.",
        "- 끝내 확인 불가능한 항목은 추측하지 말고 반드시 `\"원문 확인 필요\"`로 명시한다.",
        "- 데이터에 없는 사실(마감일, 자격요건, 근무지, 연봉 등)은 절대로 추측해서 채우지 않는다.",
    ]

    if p["extra_notes"]:
        lines.extend(["", "# 추가 메모", p["extra_notes"]])

    lines.extend(
        [
            "",
            "# 4. 출력 형식",
            "선별된 공고가 없으면 반드시 아래와 같이 출력한다:",
            "`최근 수집 기준 조건에 맞는 신규 공고 없음`",
            "",
            "선별된 공고가 있으면 **`[그룹 A: 1순위 관심 업권·직무]`**와 **`[그룹 B: 2순위 추천 공고]`**로 나누어 아래 열 구성의 Markdown 표로 출력한다.",
            "",
            "| 기업명 | 공고명 및 핵심 직무 (1줄 요약) | 고용형태 | 근무지 (세부 시·구) | 지원자격 및 우대사항 (보유 스킬·자격증 매칭 강조) | 접수 마감일시 | 공고 원문 URL |",
            "|---|---|---|---|---|---|---|",
            "",
            "- 고용형태 표기 기준: `정규직` / `채용연계형 인턴` / `체험형 인턴` / `계약직` / `파트타임` (불분명 시 `원문 확인 필요`)",
            "- 접수 마감일시: 채용 시 마감 포함, 기준 날짜 이전 마감 공고는 제외",
            "- 접근 실패/로그인 필요/차단된 사이트가 있는 경우에만 표 아래에 **`## 참고: 접근 실패 / 차단 사이트`** 섹션을 덧붙인다.",
            "",
        ]
    )
    return "\n".join(lines)


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))


def url_to_site_id(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    host = re.sub(r"[^a-z0-9]+", "-", parts.netloc.lower()).strip("-") or "url"
    short_hash = sha256_text(url)[:6]
    return f"adhoc-{host}-{short_hash}"


def resolve_search_queries(site: dict[str, Any], profile: dict[str, Any] | None) -> list[str]:
    """url_template의 {query}에 넣을 검색 키워드 목록을 결정합니다."""
    max_q = max(1, int(site.get("max_queries") or 3))
    queries: list[str] = []
    if profile:
        queries = [q.strip() for q in profile.get("search_keywords", []) if str(q).strip()]
        if not queries:
            roles = [r.strip() for r in profile.get("target_roles", []) if str(r).strip()]
            exp = [e.strip() for e in profile.get("experience_levels", []) if str(e).strip()]
            if roles:
                suffix = f" {exp[0]}" if exp and exp[0] not in ("경력 무관", "무관") else ""
                queries = [f"{r}{suffix}" for r in roles]
    if not queries:
        default_q = str(site.get("default_query") or "신입").strip() or "신입"
        queries = [default_q]
    return queries[:max_q]


def select_targets(
    config: dict[str, Any],
    site_ids: list[str] | None = None,
    urls: list[str] | None = None,
    profile: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    settings = config["settings"]
    default_wait = int(settings.get("wait_ms") or 2500)
    targets: list[dict[str, Any]] = []

    if urls:
        for idx, raw_url in enumerate(urls, start=1):
            u = raw_url.strip()
            if not u:
                continue
            targets.append(
                {
                    "id": url_to_site_id(u),
                    "name": f"임시 URL #{idx}",
                    "category": "단건",
                    "url": u,
                    "wait_selector": "",
                    "wait_ms": default_wait,
                    "link_filter_regex": "",
                }
            )
        return targets

    requested = set(site_ids or [])
    for site in config.get("sites", []):
        if not isinstance(site, dict):
            continue
        sid = str(site.get("id") or "").strip()
        url = str(site.get("url") or "").strip()
        url_template = str(site.get("url_template") or "").strip()
        if not url and not url_template:
            continue
        if requested:
            if sid not in requested:
                continue
        else:
            if not site.get("enabled", False):
                continue

        base_name = str(site.get("name") or sid or url or url_template)
        category = str(site.get("category") or "")
        wait_selector = str(site.get("wait_selector") or "")
        wait_ms = int(site.get("wait_ms") or default_wait)
        link_filter = str(site.get("link_filter_regex") or "")

        if url_template and "{query}" in url_template:
            queries = resolve_search_queries(site, profile)
            for idx, kw in enumerate(queries, start=1):
                encoded = urllib.parse.quote_plus(kw)
                expanded_url = url_template.replace("{query}", encoded)
                target_id = sid if len(queries) == 1 else f"{sid}--q{idx}"
                targets.append(
                    {
                        "id": target_id or url_to_site_id(expanded_url),
                        "name": f"{base_name} [{kw}]",
                        "category": category,
                        "url": expanded_url,
                        "wait_selector": wait_selector,
                        "wait_ms": wait_ms,
                        "link_filter_regex": link_filter,
                    }
                )
        else:
            final_url = url or url_template
            targets.append(
                {
                    "id": sid or url_to_site_id(final_url),
                    "name": base_name,
                    "category": category,
                    "url": final_url,
                    "wait_selector": wait_selector,
                    "wait_ms": wait_ms,
                    "link_filter_regex": link_filter,
                }
            )
    return targets


def chunk_list(items: list[Any], size: int) -> list[list[Any]]:
    step = max(1, int(size or 2))
    return [items[i : i + step] for i in range(0, len(items), step)]


def render_batch_js(
    targets: list[dict[str, Any]],
    settings: dict[str, Any],
    template_path: Path = DEFAULT_TEMPLATE_PATH,
) -> str:
    if not template_path.exists():
        raise FileNotFoundError(f"JS 템플릿 파일을 찾을 수 없습니다: {template_path}")
    tpl = template_path.read_text(encoding="utf-8")
    return (
        tpl.replace("__TARGETS_JSON__", json.dumps(targets, ensure_ascii=False, indent=2))
        .replace("__DEFAULT_WAIT_MS__", str(int(settings.get("wait_ms") or 2500)))
        .replace("__MAX_TEXT_CHARS__", str(int(settings.get("max_text_chars") or 4000)))
        .replace("__MAX_LINKS__", str(int(settings.get("max_links") or 50)))
    )


def parse_marker_json(stdout_text: str) -> list[dict[str, Any]]:
    start_idx = stdout_text.find(JSON_START_MARKER)
    end_idx = stdout_text.find(JSON_END_MARKER)
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        payload = stdout_text[start_idx + len(JSON_START_MARKER) : end_idx].strip()
    else:
        payload = stdout_text.strip()
        arr_start = payload.find("[")
        arr_end = payload.rfind("]")
        if arr_start != -1 and arr_end != -1 and arr_end > arr_start:
            payload = payload[arr_start : arr_end + 1]
    parsed = json.loads(payload)
    if isinstance(parsed, dict):
        if isinstance(parsed.get("items"), list):
            return parsed["items"]
        if isinstance(parsed.get("results"), list):
            return parsed["results"]
        return [parsed]
    if not isinstance(parsed, list):
        raise ValueError("추출 결과 JSON은 배열(list)이어야 합니다.")
    return parsed


def keyword_match(text: str, keywords: dict[str, Any]) -> bool:
    include = [str(k).strip().lower() for k in keywords.get("include", []) if str(k).strip()]
    exclude = [str(k).strip().lower() for k in keywords.get("exclude", []) if str(k).strip()]
    haystack = text.lower()
    if exclude and any(ex in haystack for ex in exclude):
        return False
    if include and not any(inc in haystack for inc in include):
        return False
    return True


def normalize_extracted_item(item: dict[str, Any]) -> dict[str, Any]:
    url = str(item.get("url") or "").strip()
    sid = str(item.get("id") or "").strip() or (url_to_site_id(url) if url else "unknown")
    raw_links = item.get("links") if isinstance(item.get("links"), list) else []
    links: list[dict[str, str]] = []
    seen_hrefs: set[str] = set()
    for link in raw_links:
        if isinstance(link, str):
            href = link.strip()
            text = ""
        elif isinstance(link, dict):
            href = str(link.get("href") or link.get("url") or "").strip()
            text = str(link.get("text") or link.get("title") or "").strip()
        else:
            continue
        if not href or not re.match(r"^https?://", href, re.I):
            continue
        norm = normalize_url(href)
        if norm in seen_hrefs:
            continue
        seen_hrefs.add(norm)
        links.append({"text": text[:200], "href": href})

    iframe_urls = [
        str(u).strip()
        for u in (item.get("iframeUrls") if isinstance(item.get("iframeUrls"), list) else [])
        if str(u).strip()
    ]
    status = str(item.get("status") or "extracted").strip().lower()
    if status not in {"extracted", "blocked", "error"}:
        status = "extracted"

    return {
        "id": sid,
        "name": str(item.get("name") or sid or url),
        "category": str(item.get("category") or ""),
        "url": url,
        "finalUrl": str(item.get("finalUrl") or url),
        "title": str(item.get("title") or ""),
        "text": str(item.get("text") or ""),
        "links": links,
        "iframeUrls": iframe_urls,
        "status": status,
        "reason": str(item.get("reason") or ""),
        "error": str(item.get("error") or ""),
    }


def load_calendar_jobs(config_path: Path, settings: dict[str, Any]) -> list[dict[str, Any]]:
    cal_path = resolve_calendar_jobs_path(config_path, settings)
    data = load_json(cal_path, default={"jobs": []})
    if isinstance(data, dict) and isinstance(data.get("jobs"), list):
        return [j for j in data["jobs"] if isinstance(j, dict)]
    if isinstance(data, list):
        return [j for j in data if isinstance(j, dict)]
    return []


def process_results(
    raw_items: list[dict[str, Any]],
    config: dict[str, Any],
    config_path: Path,
    state_dir: Path,
    dry_run: bool = False,
    source: str = "collect",
) -> dict[str, Any]:
    state_dir.mkdir(parents=True, exist_ok=True)
    seen_path = state_dir / "seen_jobs.json"
    latest_path = state_dir / "latest_collect.json"
    last_run_path = state_dir / "last_run.json"

    seen_data = load_json(seen_path, default={"sites": {}})
    if not isinstance(seen_data, dict) or not isinstance(seen_data.get("sites"), dict):
        seen_data = {"sites": {}}

    keywords = config.get("keywords") or {"include": [], "exclude": []}
    calendar_jobs = load_calendar_jobs(config_path, config["settings"])
    calendar_urls = {
        normalize_url(str(j.get("url") or ""))
        for j in calendar_jobs
        if isinstance(j, dict) and j.get("url")
    }
    calendar_urls.discard("")

    run_ts = now_iso()
    processed_items: list[dict[str, Any]] = []
    totals = {
        "total_sites": 0,
        "extracted": 0,
        "blocked": 0,
        "error": 0,
        "new_links": 0,
        "calendar_skipped_links": 0,
        "text_changed_sites": 0,
    }

    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        item = normalize_extracted_item(raw)
        totals["total_sites"] += 1
        sid = item["id"]
        site_state = seen_data["sites"].get(sid)
        if not isinstance(site_state, dict):
            site_state = {"seen_urls": [], "last_text_hash": "", "last_seen_at": ""}

        prev_seen = {normalize_url(u) for u in site_state.get("seen_urls", []) if isinstance(u, str)}
        prev_hash = str(site_state.get("last_text_hash") or "")

        new_links: list[dict[str, str]] = []
        filtered_out = 0
        calendar_skipped = 0
        text_changed = False
        text_hash = sha256_text(item["text"]) if item["text"] else ""

        if item["status"] == "extracted":
            totals["extracted"] += 1
            if prev_hash and text_hash and text_hash != prev_hash:
                text_changed = True
                totals["text_changed_sites"] += 1

            for link in item["links"]:
                norm = normalize_url(link["href"])
                if not norm or norm in prev_seen:
                    continue
                if norm in calendar_urls:
                    calendar_skipped += 1
                    totals["calendar_skipped_links"] += 1
                    continue
                if keyword_match(f"{link['text']} {link['href']}", keywords):
                    new_links.append(link)
                else:
                    filtered_out += 1

            totals["new_links"] += len(new_links)

            if not dry_run:
                merged_seen = list(site_state.get("seen_urls", []))
                merged_set = {normalize_url(u) for u in merged_seen if isinstance(u, str)}
                for link in item["links"]:
                    norm = normalize_url(link["href"])
                    if norm and norm not in merged_set:
                        merged_set.add(norm)
                        merged_seen.append(link["href"])
                if len(merged_seen) > 2000:
                    merged_seen = merged_seen[-2000:]
                seen_data["sites"][sid] = {
                    "name": item["name"],
                    "url": item["url"],
                    "seen_urls": merged_seen,
                    "last_text_hash": text_hash or prev_hash,
                    "last_seen_at": run_ts,
                }
        elif item["status"] == "blocked":
            totals["blocked"] += 1
        else:
            totals["error"] += 1

        processed_items.append(
            {
                **item,
                "text_hash": text_hash,
                "text_changed": text_changed,
                "new_links": new_links,
                "calendar_skipped_links": calendar_skipped,
                "filtered_out_new_links": filtered_out,
                "text_excerpt": item["text"][:1500],
            }
        )

    payload = {
        "collected_at": run_ts,
        "date": today_str(),
        "source": source,
        "dry_run": dry_run,
        "summary": totals,
        "items": processed_items,
    }

    output_dir = resolve_output_dir(config_path, config["settings"])
    raw_dir = output_dir / "raw"
    raw_stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    raw_file = raw_dir / f"{raw_stamp}.json"
    save_json(raw_file, payload)
    save_json(latest_path, payload)

    if not dry_run:
        save_json(seen_path, seen_data)
        save_json(
            last_run_path,
            {
                "last_run_date": today_str(),
                "last_run_at": run_ts,
                "source": source,
                "summary": totals,
            },
        )

    payload["raw_file"] = str(raw_file)
    payload["latest_file"] = str(latest_path)
    return payload


def is_aside_connected(aside_cli: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            [aside_cli, "account", "list"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            return False, f"aside account list 종료코드 {proc.returncode}: {out.strip()[:300]}"
    except Exception as exc:
        return False, str(exc)

    try:
        proc2 = subprocess.run(
            [aside_cli, "browser", "profiles"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        out2 = (proc2.stdout or "") + "\n" + (proc2.stderr or "")
        if proc2.returncode == 0:
            compact = out2.replace(" ", "").lower()
            if '"connected":true' in compact:
                return True, "Aside 프로필 연결됨"
            if '"connected":false' in compact:
                return False, "Aside 브라우저 프로필이 연결되지 않음 (connected: false)"
    except Exception:
        pass
    return True, "Aside CLI 응답 정상"


def wait_for_aside(aside_cli: str, wait_sec: int) -> tuple[bool, str]:
    deadline = time.time() + max(0, wait_sec)
    last_msg = ""
    while True:
        ok, msg = is_aside_connected(aside_cli)
        if ok:
            return True, msg
        last_msg = msg
        if time.time() >= deadline:
            return False, last_msg
        time.sleep(5)


def run_aside_batch(
    batch_targets: list[dict[str, Any]],
    settings: dict[str, Any],
    agent: str,
    batch_index: int,
    total_batches: int,
) -> list[dict[str, Any]]:
    aside_cli = resolve_aside_cli(settings)
    if not aside_cli:
        raise RuntimeError("Aside CLI를 찾을 수 없습니다. PATH에 추가하거나 ASIDE_CLI 환경변수를 설정하세요.")
    aside_account = resolve_aside_account(settings)
    js_code = render_batch_js(batch_targets, settings)

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".js",
        prefix=f"aside_jobs_b{batch_index}_",
        delete=False,
    ) as tf:
        tf.write(js_code)
        tmp_js_path = Path(tf.name)

    try:
        cmd = [aside_cli, "repl"]
        if aside_account:
            cmd.extend(["--account", aside_account])
        cmd.extend(
            [
                "--agent",
                agent,
                "--title",
                f"Job scraping batch {batch_index}/{total_batches} ({len(batch_targets)} sites)",
                "--file",
                str(tmp_js_path),
            ]
        )
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=150,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        if proc.returncode != 0:
            raise RuntimeError(
                f"Aside REPL 실패 (exit={proc.returncode}): {(stderr or stdout).strip()[:500]}"
            )
        return parse_marker_json(stdout)
    finally:
        try:
            tmp_js_path.unlink(missing_ok=True)
        except Exception:
            pass


def build_fallback_markdown(payload: dict[str, Any]) -> str:
    date_str = str(payload.get("date") or today_str())
    summary = payload.get("summary") or {}
    items = payload.get("items") or []

    new_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
    unchanged_sites: list[dict[str, Any]] = []
    problem_sites: list[dict[str, Any]] = []

    for item in items:
        status = item.get("status")
        if status == "extracted":
            nlinks = item.get("new_links") or []
            if nlinks or item.get("text_changed"):
                for lk in nlinks:
                    new_items.append((item, lk))
                if not nlinks and item.get("text_changed"):
                    new_items.append(
                        (item, {"text": "(본문 내용 변동 감지)", "href": item.get("finalUrl") or item.get("url")})
                    )
            else:
                unchanged_sites.append(item)
        else:
            problem_sites.append(item)

    lines = [
        f"# {date_str} 채용공고 브리핑",
        "",
        f"- 수집 시각: {payload.get('collected_at', '')}",
        f"- 전체 대상: {summary.get('total_sites', len(items))}개 | 성공: {summary.get('extracted', 0)}개 | 차단/로그인필요: {summary.get('blocked', 0)}개 | 오류: {summary.get('error', 0)}개",
        f"- 신규 링크: {summary.get('new_links', 0)}건 | 본문 변동 대상: {summary.get('text_changed_sites', 0)}개",
        "",
        "## 1. 신규 공고 / 변동 사항",
    ]
    if new_items:
        for site, lk in new_items:
            title = (lk.get("text") or "").strip() or "(제목 없음)"
            href = (lk.get("href") or "").strip()
            lines.append(f"- **[{site.get('name', site.get('id', ''))}]** {title} — {href}")
    else:
        lines.append("- 새로 감지된 공고가 없습니다.")

    lines.extend(["", "## 2. 변동 없음"])
    if unchanged_sites:
        for site in unchanged_sites:
            lines.append(f"- {site.get('name', site.get('id', ''))} ({site.get('url', '')})")
    else:
        lines.append("- 해당 없음")

    lines.extend(["", "## 3. 접근 실패 / 로그인 필요 / 차단"])
    if problem_sites:
        for site in problem_sites:
            detail = site.get("reason") or site.get("error") or site.get("status")
            lines.append(
                f"- **{site.get('name', site.get('id', ''))}** (`{site.get('status')}`): {detail} — {site.get('url', '')}"
            )
        lines.append("")
        lines.append("> 차단/로그인 필요 사이트는 우회하지 않습니다. 실제 Aside 브라우저에서 로그인 상태나 보안 확인 여부를 직접 확인해 주세요.")
    else:
        lines.append("- 모든 사이트에 정상 접근했습니다.")

    lines.append("")
    return "\n".join(lines)


_JOB_EVENT_INCLUDE_RE = re.compile(r"채용|지원\s*마감|최종제출|인터뷰|면접|인턴|공개\s*채용|서류\s*마감|코테|코딩\s*테스트")
_JOB_EVENT_EXCLUDE_RE = re.compile(r"생일|기념일|병원|치과|예약|백업|동기화|이벤트\s*종료", re.I)
_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")


def _extract_company_and_title(summary: str, description: str) -> tuple[str, str]:
    s = summary.strip()
    desc = description or ""

    m_job = re.search(r"공고명\s*:\s*(.+)", desc)
    title = m_job.group(1).strip() if m_job else s

    m_br = re.match(r"^\[([^\]]+)\]\s*(.*)$", title)
    if m_br:
        company = m_br.group(1).strip()
    else:
        m_br_s = re.match(r"^\[([^\]]+)\]\s*(.*)$", s)
        if m_br_s:
            company = m_br_s.group(1).strip()
        else:
            company = re.split(r"\s+", s, maxsplit=1)[0].strip()
    return company, title


def _extract_job_url(description: str) -> str:
    if not description:
        return ""
    for m in _URL_RE.finditer(description):
        u = m.group(0).rstrip(".,);")
        if "google.com/calendar" in u:
            continue
        return u
    return ""


def _is_job_event(summary: str, description: str, event_type: str = "") -> bool:
    if event_type == "birthday":
        return False
    s = (summary or "").strip()
    d = description or ""
    if not s:
        return False
    if "[채용 공고 정보]" in d:
        return True
    if _JOB_EVENT_EXCLUDE_RE.search(s):
        return False
    return bool(_JOB_EVENT_INCLUDE_RE.search(s))


def extract_job_events_from_gcalendar(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    extracted: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        summary = str(ev.get("summary") or "").strip()
        desc = str(ev.get("description") or "")
        ev_type = str(ev.get("eventType") or "")
        if not _is_job_event(summary, desc, ev_type):
            continue
        start_obj = ev.get("start") if isinstance(ev.get("start"), dict) else {}
        end_obj = ev.get("end") if isinstance(ev.get("end"), dict) else {}
        raw_end = str(
            end_obj.get("dateTime")
            or end_obj.get("date")
            or start_obj.get("dateTime")
            or start_obj.get("date")
            or ""
        )
        deadline = raw_end[:10] if len(raw_end) >= 10 else raw_end
        company, title = _extract_company_and_title(summary, desc)
        extracted.append(
            {
                "event_id": str(ev.get("id") or ""),
                "company": company,
                "title": title,
                "summary": summary,
                "deadline": deadline,
                "url": _extract_job_url(desc),
                "source": "gcalendar",
            }
        )
    return extracted


def _unfold_ics_lines(ics_text: str) -> list[str]:
    text = ics_text.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for line in text.split("\n"):
        if (line.startswith(" ") or line.startswith("\t")) and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _unescape_ics_value(val: str) -> str:
    return (
        val.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _ics_date_to_ymd(raw: str) -> str:
    m = re.match(r"^(\d{4})(\d{2})(\d{2})", (raw or "").strip())
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return raw.strip()


def parse_ics_events(ics_text: str) -> list[dict[str, Any]]:
    lines = _unfold_ics_lines(ics_text)
    events: list[dict[str, Any]] = []
    cur: dict[str, str] | None = None
    for line in lines:
        if line.strip() == "BEGIN:VEVENT":
            cur = {}
            continue
        if line.strip() == "END:VEVENT":
            if cur is not None:
                summary = _unescape_ics_value(cur.get("SUMMARY", "")).strip()
                desc = _unescape_ics_value(cur.get("DESCRIPTION", ""))
                if _is_job_event(summary, desc, ""):
                    company, title = _extract_company_and_title(summary, desc)
                    raw_end = cur.get("DTEND") or cur.get("DTSTART") or ""
                    events.append(
                        {
                            "event_id": cur.get("UID", "").strip(),
                            "company": company,
                            "title": title,
                            "summary": summary,
                            "deadline": _ics_date_to_ymd(raw_end),
                            "url": _extract_job_url(desc),
                            "source": "ics",
                        }
                    )
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        left, val = line.split(":", 1)
        key = left.split(";", 1)[0].strip().upper()
        if key in {"UID", "SUMMARY", "DESCRIPTION", "DTSTART", "DTEND"}:
            cur[key] = val
    return events


def merge_calendar_jobs(existing: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    by_id: dict[str, int] = {}
    by_key: dict[tuple[str, str], int] = {}

    def _upsert(item: dict[str, Any]) -> None:
        if not isinstance(item, dict):
            return
        eid = str(item.get("event_id") or "").strip()
        company = str(item.get("company") or "").strip()
        title = str(item.get("title") or item.get("summary") or "").strip()
        key = (company.lower(), re.sub(r"\s+", " ", title).lower())
        idx = by_id.get(eid) if eid else None
        if idx is None and key[1]:
            idx = by_key.get(key)
        if idx is not None:
            merged[idx] = {**merged[idx], **{k: v for k, v in item.items() if v != ""}}
        else:
            new_idx = len(merged)
            merged.append(dict(item))
            if eid:
                by_id[eid] = new_idx
            if key[1]:
                by_key[key] = new_idx

    for e in existing:
        _upsert(e)
    for inc in incoming:
        _upsert(inc)

    merged.sort(key=lambda x: (str(x.get("deadline") or "9999-99-99"), str(x.get("company") or "")))
    return merged


def load_filter_prompt(config_path: Path, settings: dict[str, Any]) -> str:
    prompt_path = resolve_filter_prompt_path(config_path, settings)
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8", errors="replace").strip()
    profile = load_profile(config_path, settings)
    if profile:
        return render_filter_prompt_from_profile(profile).strip()
    return ""


def _resolve_llm_config(settings: dict[str, Any]) -> tuple[str, str, str] | None:
    """(endpoint_url, api_key, model)을 반환. 비활성 또는 키 누락 시 None."""
    provider = str(settings.get("llm_provider") or "openai_compatible").strip().lower()
    if provider in {"none", "off", "disabled", ""}:
        return None

    model = str(settings.get("llm_model") or "gpt-4o-mini").strip()

    if provider == "gemini":
        endpoint = str(settings.get("llm_base_url") or GEMINI_OPENAI_CHAT_URL).strip()
        if endpoint and not endpoint.rstrip("/").endswith("/chat/completions"):
            endpoint = endpoint.rstrip("/") + "/chat/completions"
        key_env = str(settings.get("llm_api_key_env") or "GEMINI_API_KEY").strip()
        api_key = os.environ.get(key_env, "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            return None
        gemini_model = str(settings.get("llm_model") or "").strip()
        if not gemini_model or gemini_model == "gpt-4o-mini":
            gemini_model = DEFAULT_GEMINI_MODEL
        return endpoint, api_key, gemini_model

    if provider == "nvidia_nim":
        endpoint = str(settings.get("llm_base_url") or NVIDIA_NIM_CHAT_URL).strip()
        key_env = str(settings.get("llm_api_key_env") or "NVIDIA_API_KEY").strip()
        api_key = os.environ.get(key_env, "").strip() or os.environ.get("NVIDIA_API_KEY", "").strip()
        if not api_key:
            return None
        return endpoint, api_key, model

    # openai_compatible (OpenAI, Gemini OpenAI호환, OpenRouter, Ollama, vLLM 등 범용)
    raw_base_url = str(settings.get("llm_base_url") or "").strip()
    endpoint = raw_base_url or DEFAULT_OPENAI_CHAT_URL
    if endpoint and not endpoint.rstrip("/").endswith("/chat/completions"):
        endpoint = endpoint.rstrip("/") + "/chat/completions"
    key_env = str(settings.get("llm_api_key_env") or "OPENAI_API_KEY").strip()
    api_key = (
        os.environ.get(key_env, "").strip()
        or os.environ.get("LLM_API_KEY", "").strip()
        or os.environ.get("OPENAI_API_KEY", "").strip()
    )
    if api_key:
        return endpoint, api_key, model
    if not raw_base_url:
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if gemini_key:
            return GEMINI_OPENAI_CHAT_URL, gemini_key, DEFAULT_GEMINI_MODEL
    return None


def call_llm_summary(
    payload: dict[str, Any],
    settings: dict[str, Any],
    filter_prompt: str = "",
    calendar_jobs: list[dict[str, Any]] | None = None,
) -> str | None:
    resolved = _resolve_llm_config(settings)
    if not resolved:
        return None
    endpoint, api_key, model = resolved

    compact_items = []
    for item in payload.get("items") or []:
        compact_items.append(
            {
                "name": item.get("name"),
                "category": item.get("category"),
                "url": item.get("url"),
                "status": item.get("status"),
                "reason": item.get("reason"),
                "error": item.get("error"),
                "text_changed": item.get("text_changed"),
                "new_links": (item.get("new_links") or [])[:40],
                "text": (item.get("text") or item.get("text_excerpt") or "")[:2500],
            }
        )

    cal_compact = [
        {
            "company": j.get("company"),
            "title": j.get("title") or j.get("summary"),
            "deadline": j.get("deadline"),
            "url": j.get("url"),
        }
        for j in (calendar_jobs or [])
    ]

    system_prompt = filter_prompt.strip() or (
        "너는 구직자의 프로필에 맞춰 채용공고를 선별하는 한국어 채용 브리핑 비서다. "
        "데이터에 없는 사실은 추측하지 말고 \"원문 확인 필요\"로 표시한다."
    )

    user_prompt = (
        f"기준 날짜(오늘): {payload.get('date') or today_str()}\n"
        "아래 JSON은 Aside 브라우저로 수집한 채용 사이트 결과입니다.\n"
        "시스템 지침의 선별 대상(그룹 A/B), 필수 제외 조건, 애매한 경우 처리 원칙, 출력 형식(Markdown 표)을 정확히 따라 정리하세요.\n"
        "이미 캘린더에 등록된 공고와 기업명+공고명/직무 또는 URL이 일치하는 공고는 반드시 제외하세요. "
        "(동일 기업이라도 명백히 다른 부서·직무·전형이면 포함하되 [캘린더에 동일 기업 타 공고 등록됨] 표기)\n"
        "개별 공고 링크가 적거나 본문 기반인 사이트는 `text` 안의 공고 목록까지 함께 확인하세요.\n\n"
        f"이미 캘린더에 등록된 공고 (중복 제외 대상, {len(cal_compact)}건):\n{json.dumps(cal_compact, ensure_ascii=False)}\n\n"
        f"수집 요약: {json.dumps(payload.get('summary') or {}, ensure_ascii=False)}\n"
        f"수집 데이터:\n{json.dumps(compact_items, ensure_ascii=False)}"
    )

    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.15,
            "max_tokens": 3500,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            content = str(msg.get("content") or "").strip()
            if content:
                return content
    except Exception as exc:
        print(f"[경고] LLM 요약 호출 실패, 기본 Markdown 포맷으로 폴백합니다: {type(exc).__name__}", file=sys.stderr)
    return None


def send_notification(title: str, message: str, settings: dict[str, Any]) -> tuple[bool, str]:
    notif = settings.get("notification") or {}
    provider = str(notif.get("provider") or "ntfy").strip().lower()

    if provider == "ntfy":
        topic = str(notif.get("ntfy_topic") or "").strip()
        if not topic:
            return False, "ntfy_topic이 비어 있습니다."
        url = f"https://ntfy.sh/{urllib.parse.quote(topic, safe='')}"
        req = urllib.request.Request(
            url,
            data=message.encode("utf-8"),
            headers={"Title": title, "Priority": "default"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return 200 <= resp.status < 300, f"ntfy HTTP {resp.status}"

    if provider == "telegram":
        token_env = str(notif.get("telegram_bot_token_env") or "TELEGRAM_BOT_TOKEN").strip()
        token = os.environ.get(token_env, "").strip()
        chat_id = str(notif.get("telegram_chat_id") or "").strip()
        if not token or not chat_id:
            return False, f"텔레그램 설정 누락 (환경변수 {token_env} 또는 telegram_chat_id 확인)"
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": f"{title}\n\n{message}"}).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            return 200 <= resp.status < 300, f"telegram HTTP {resp.status}"

    if provider == "discord":
        webhook = str(notif.get("discord_webhook_url") or "").strip()
        if not webhook:
            return False, "discord_webhook_url이 비어 있습니다."
        payload = json.dumps({"content": f"**{title}**\n{message}"[:1950]}).encode("utf-8")
        req = urllib.request.Request(
            webhook,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return 200 <= resp.status < 300, f"discord HTTP {resp.status}"

    return False, f"지원하지 않는 알림 provider: {provider}"


def _prompt_csv(label: str, default_items: list[str]) -> list[str]:
    default_str = ", ".join(default_items)
    raw = input(f"{label} (쉼표 구분, 엔터 시 [{default_str}]): ").strip()
    if not raw:
        return list(default_items)
    return parse_csv_list(raw)


def _prompt_text(label: str, default_val: str = "") -> str:
    suffix = f" (엔터 시 [{default_val}])" if default_val else ""
    raw = input(f"{label}{suffix}: ").strip()
    return raw if raw else default_val


def cmd_setup(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    config_dir = config_path.parent
    config_dir.mkdir(parents=True, exist_ok=True)

    template_sites = load_json(EXAMPLE_SITES_PATH, default=DEFAULT_CONFIG)
    if not isinstance(template_sites, dict):
        template_sites = dict(DEFAULT_CONFIG)
    template_sites["settings"] = merge_settings(template_sites)

    template_profile = normalize_profile(load_json(EXAMPLE_PROFILE_PATH, default=DEFAULT_PROFILE))

    profile_path = resolve_profile_path(config_path, template_sites["settings"])
    prompt_path = resolve_filter_prompt_path(config_path, template_sites["settings"])

    created: list[str] = []
    skipped: list[str] = []

    if args.non_interactive:
        if args.force or not config_path.exists():
            save_json(config_path, template_sites)
            created.append(str(config_path))
        else:
            skipped.append(str(config_path))

        if args.force or not profile_path.exists():
            save_profile(profile_path, template_profile)
            created.append(str(profile_path))
        else:
            skipped.append(str(profile_path))

        if args.force or not prompt_path.exists():
            active_profile = normalize_profile(load_json(profile_path, default=template_profile))
            prompt_path.write_text(render_filter_prompt_from_profile(active_profile), encoding="utf-8", newline="\n")
            created.append(str(prompt_path))
        else:
            skipped.append(str(prompt_path))

        print(json.dumps({"mode": "non-interactive", "created": created, "skipped": skipped}, ensure_ascii=False, indent=2))
        return 0

    print("=== Aside 채용공고 자동수집기 초기 설정 ===")
    print("엔터를 누르면 기본 예시 값이 적용됩니다.\n")

    profile = dict(template_profile)
    profile["profile_name"] = _prompt_text("1) 프로필 이름", profile["profile_name"])
    profile["target_roles"] = _prompt_csv("2) 핵심 희망 직무", profile["target_roles"])
    profile["experience_levels"] = _prompt_csv("3) 희망 경력/포지션", profile["experience_levels"])
    profile["employment_types"] = _prompt_csv("4) 희망 고용형태", profile["employment_types"])
    profile["primary_industries"] = _prompt_csv("5) 1순위 관심 업권", profile["primary_industries"])
    profile["secondary_roles"] = _prompt_csv("6) 2순위 연관 직무", profile["secondary_roles"])
    profile["secondary_industries"] = _prompt_csv("7) 2순위 연관 업권", profile["secondary_industries"])
    profile["skills_and_certs"] = _prompt_csv("8) 보유 스킬·자격증", profile["skills_and_certs"])

    locs = dict(profile["locations"])
    locs["preferred"] = _prompt_csv("9) 희망 근무지 (우선 포함)", locs["preferred"])
    locs["conditional"] = _prompt_csv("10) 조건부 근무지 (통근 부담 표기)", locs["conditional"])
    locs["excluded"] = _prompt_csv("11) 제외 근무지", locs["excluded"])
    profile["locations"] = locs

    default_kw = [f"{r} {profile['experience_levels'][0]}" if profile["experience_levels"] else r for r in profile["target_roles"][:3]]
    profile["search_keywords"] = _prompt_csv("12) 검색형 사이트용 키워드", default_kw)
    profile["extra_notes"] = _prompt_text("13) 추가 필터링 메모(선택)", profile["extra_notes"])

    preset_sites = list(template_sites.get("sites") or [])
    if preset_sites:
        print("\n사용할 기본 채용 사이트를 선택하세요:")
        for idx, s in enumerate(preset_sites, start=1):
            print(f"  {idx}. {s.get('name')} ({s.get('id')})")
        raw_sel = input("활성화할 번호를 쉼표로 입력 (엔터 시 전체 활성화): ").strip()
        if raw_sel:
            selected_idx = set()
            for tok in re.split(r"[,;\s]+", raw_sel):
                if tok.isdigit():
                    selected_idx.add(int(tok))
            for idx, s in enumerate(preset_sites, start=1):
                s["enabled"] = idx in selected_idx
        else:
            for s in preset_sites:
                s["enabled"] = True
    else:
        print("\n기본 제공 채용 사이트는 비어 있습니다(면책 및 범용성 유지).")
        first_url = input("지금 바로 추가할 채용 사이트 URL이 있으면 입력 (엔터 시 건너뛰기, 나중에 `add`로 추가): ").strip()
        if first_url:
            first_name = _prompt_text("사이트 표시 이름", "내 채용 사이트 1")
            first_id = url_to_site_id(first_url)
            entry: dict[str, Any] = {
                "id": first_id,
                "name": first_name,
                "category": "직접추가",
                "enabled": True,
                "wait_selector": "",
                "wait_ms": int(template_sites["settings"].get("wait_ms") or 2500),
                "link_filter_regex": "",
                "notes": "setup에서 직접 추가",
            }
            if "{query}" in first_url:
                entry["url_template"] = first_url
                entry["default_query"] = "신입"
                entry["max_queries"] = 3
            else:
                entry["url"] = first_url
            preset_sites.append(entry)

    if args.force or not config_path.exists():
        template_sites["sites"] = preset_sites
        save_json(config_path, template_sites)
        created.append(str(config_path))
    else:
        existing_cfg = load_config(config_path)
        existing_ids = {s.get("id") for s in existing_cfg.get("sites", []) if isinstance(s, dict)}
        for s in preset_sites:
            if s.get("id") not in existing_ids:
                existing_cfg["sites"].append(s)
        save_json(config_path, existing_cfg)
        created.append(f"{config_path} (프리셋 병합)")

    save_profile(profile_path, profile)
    created.append(str(profile_path))

    prompt_path.write_text(render_filter_prompt_from_profile(profile), encoding="utf-8", newline="\n")
    created.append(str(prompt_path))

    print("\n설정 완료!")
    print(json.dumps({"mode": "interactive", "created": created}, ensure_ascii=False, indent=2))
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    settings = load_config(config_path)["settings"] if config_path.exists() else dict(DEFAULT_CONFIG["settings"])
    profile_path = resolve_profile_path(config_path, settings)
    prompt_path = resolve_filter_prompt_path(config_path, settings)

    action = args.profile_command
    if action == "show":
        if not profile_path.exists():
            print(
                json.dumps(
                    {"exists": False, "profile_file": str(profile_path), "hint": "setup 또는 profile set을 먼저 실행하세요."},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        profile = normalize_profile(load_json(profile_path, default={}))
        print(json.dumps({"exists": True, "profile_file": str(profile_path), "profile": profile}, ensure_ascii=False, indent=2))
        return 0

    if action == "set":
        if profile_path.exists():
            profile = normalize_profile(load_json(profile_path, default=DEFAULT_PROFILE))
        else:
            profile = normalize_profile(load_json(EXAMPLE_PROFILE_PATH, default=DEFAULT_PROFILE))

        if args.name is not None:
            profile["profile_name"] = args.name.strip()
        if args.roles is not None:
            profile["target_roles"] = parse_csv_list(args.roles)
        if args.secondary_roles is not None:
            profile["secondary_roles"] = parse_csv_list(args.secondary_roles)
        if args.industries is not None:
            profile["primary_industries"] = parse_csv_list(args.industries)
        if args.secondary_industries is not None:
            profile["secondary_industries"] = parse_csv_list(args.secondary_industries)
        if args.experience is not None:
            profile["experience_levels"] = parse_csv_list(args.experience)
        if args.employment is not None:
            profile["employment_types"] = parse_csv_list(args.employment)
        if args.skills is not None:
            profile["skills_and_certs"] = parse_csv_list(args.skills)
        if args.preferred_locations is not None:
            profile["locations"]["preferred"] = parse_csv_list(args.preferred_locations)
        if args.conditional_locations is not None:
            profile["locations"]["conditional"] = parse_csv_list(args.conditional_locations)
        if args.excluded_locations is not None:
            profile["locations"]["excluded"] = parse_csv_list(args.excluded_locations)
        if args.keywords is not None:
            profile["search_keywords"] = parse_csv_list(args.keywords)
        if args.exclude_rules is not None:
            profile["exclude_rules"] = parse_csv_list(args.exclude_rules)
        if args.extra_notes is not None:
            profile["extra_notes"] = args.extra_notes.strip()

        save_profile(profile_path, profile)
        rendered_path = ""
        if not args.no_render_prompt:
            prompt_path.parent.mkdir(parents=True, exist_ok=True)
            prompt_path.write_text(render_filter_prompt_from_profile(profile), encoding="utf-8", newline="\n")
            rendered_path = str(prompt_path)

        print(
            json.dumps(
                {
                    "profile_file": str(profile_path),
                    "filter_prompt_updated": rendered_path,
                    "profile": profile,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if action == "render-prompt":
        if not profile_path.exists():
            print(json.dumps({"error": f"프로필 파일이 없습니다: {profile_path}"}, ensure_ascii=False), file=sys.stderr)
            return 1
        profile = normalize_profile(load_json(profile_path, default={}))
        prompt_path.parent.mkdir(parents=True, exist_ok=True)
        prompt_path.write_text(render_filter_prompt_from_profile(profile), encoding="utf-8", newline="\n")
        print(json.dumps({"filter_prompt_file": str(prompt_path), "profile_file": str(profile_path)}, ensure_ascii=False, indent=2))
        return 0

    print(json.dumps({"error": f"지원하지 않는 profile 명령: {action}"}, ensure_ascii=False), file=sys.stderr)
    return 1


def cmd_list(args: argparse.Namespace) -> int:
    config = load_config(Path(args.config))
    sites = config.get("sites", [])
    result = {
        "config": str(Path(args.config).resolve()),
        "total": len(sites),
        "enabled": sum(1 for s in sites if s.get("enabled", False)),
        "sites": [
            {
                "id": s.get("id", ""),
                "name": s.get("name", ""),
                "category": s.get("category", ""),
                "url": s.get("url", ""),
                "url_template": s.get("url_template", ""),
                "default_query": s.get("default_query", ""),
                "max_queries": s.get("max_queries", None),
                "enabled": bool(s.get("enabled", False)),
                "wait_selector": s.get("wait_selector", ""),
                "wait_ms": s.get("wait_ms", config["settings"]["wait_ms"]),
                "link_filter_regex": s.get("link_filter_regex", ""),
                "notes": s.get("notes", ""),
            }
            for s in sites
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    url = (args.url or "").strip()
    url_template = (args.url_template or "").strip()
    if not url and not url_template:
        print(json.dumps({"error": "--url 또는 --url-template 중 하나는 반드시 지정해야 합니다."}, ensure_ascii=False), file=sys.stderr)
        return 1

    config_path = Path(args.config)
    config = load_config(config_path)
    sites = config.get("sites", [])
    default_wait = int(config["settings"].get("wait_ms") or 2500)

    entry: dict[str, Any] = {
        "id": args.id.strip(),
        "name": args.name.strip(),
        "category": (args.category or "").strip(),
        "enabled": not args.disable,
        "wait_selector": (args.wait_selector or "").strip(),
        "wait_ms": int(args.wait_ms) if args.wait_ms is not None else default_wait,
        "link_filter_regex": (args.link_filter or "").strip(),
        "notes": (args.notes or "").strip(),
    }
    if url_template:
        entry["url_template"] = url_template
        entry["default_query"] = (args.default_query or "신입").strip()
        entry["max_queries"] = int(args.max_queries) if args.max_queries is not None else 3
    if url:
        entry["url"] = url

    action = "added"
    for i, existing in enumerate(sites):
        if isinstance(existing, dict) and existing.get("id") == entry["id"]:
            sites[i] = entry
            action = "updated"
            break
    else:
        sites.append(entry)

    config["sites"] = sites
    save_json(config_path, config)
    print(json.dumps({"action": action, "site": entry}, ensure_ascii=False, indent=2))
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = load_config(config_path)
    sites = config.get("sites", [])
    sid = args.id.strip()

    for i, existing in enumerate(sites):
        if isinstance(existing, dict) and existing.get("id") == sid:
            if args.disable:
                existing["enabled"] = False
                save_json(config_path, config)
                print(json.dumps({"action": "disabled", "id": sid}, ensure_ascii=False, indent=2))
                return 0
            removed = sites.pop(i)
            config["sites"] = sites
            save_json(config_path, config)
            print(json.dumps({"action": "removed", "site": removed}, ensure_ascii=False, indent=2))
            return 0

    print(json.dumps({"action": "not_found", "id": sid}, ensure_ascii=False, indent=2), file=sys.stderr)
    return 1


def _set_site_enabled(config_path: Path, sid: str, enabled: bool) -> int:
    config = load_config(config_path)
    for existing in config.get("sites", []):
        if isinstance(existing, dict) and existing.get("id") == sid:
            existing["enabled"] = enabled
            save_json(config_path, config)
            print(json.dumps({"action": "enabled" if enabled else "disabled", "id": sid}, ensure_ascii=False, indent=2))
            return 0
    print(json.dumps({"action": "not_found", "id": sid}, ensure_ascii=False, indent=2), file=sys.stderr)
    return 1


def cmd_enable(args: argparse.Namespace) -> int:
    return _set_site_enabled(Path(args.config), args.id.strip(), True)


def cmd_disable(args: argparse.Namespace) -> int:
    return _set_site_enabled(Path(args.config), args.id.strip(), False)


def cmd_presets(args: argparse.Namespace) -> int:
    example_data = load_json(EXAMPLE_SITES_PATH, default={"sites": []})
    preset_sites = example_data.get("sites", []) if isinstance(example_data, dict) else []

    if not args.add and not args.add_all:
        out: dict[str, Any] = {
            "preset_file": str(EXAMPLE_SITES_PATH),
            "total": len(preset_sites),
            "presets": preset_sites,
        }
        if not preset_sites:
            out["message"] = "기본 채용 사이트는 면책 및 범용성 유지를 위해 비어 있습니다. 'add' 명령으로 직접 모니터링할 사이트를 추가하세요."
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    config_path = Path(args.config)
    config = load_config(config_path)
    sites = config.get("sites", [])
    existing_ids = {s.get("id") for s in sites if isinstance(s, dict)}
    wanted = {s.get("id") for s in preset_sites} if args.add_all else {x.strip() for x in args.add if x.strip()}

    added: list[str] = []
    skipped: list[str] = []
    not_found: list[str] = []

    preset_map = {str(s.get("id")): s for s in preset_sites if isinstance(s, dict) and s.get("id")}
    for sid in sorted(wanted):
        if sid not in preset_map:
            not_found.append(sid)
            continue
        if sid in existing_ids:
            skipped.append(sid)
            continue
        sites.append(dict(preset_map[sid]))
        existing_ids.add(sid)
        added.append(sid)

    config["sites"] = sites
    save_json(config_path, config)
    print(json.dumps({"added": added, "skipped": skipped, "not_found": not_found}, ensure_ascii=False, indent=2))
    return 0


def cmd_import_legacy(args: argparse.Namespace) -> int:
    src_dir = Path(args.src).expanduser().resolve()
    if not src_dir.exists() or not src_dir.is_dir():
        print(json.dumps({"error": f"원본 폴더를 찾을 수 없습니다: {src_dir}"}, ensure_ascii=False), file=sys.stderr)
        return 1

    config_path = Path(args.config).resolve()
    dest_dir = config_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)

    candidates = ["sites.json", "filter_prompt.md", "calendar_jobs.json", "profile.json"]
    copied: list[str] = []
    skipped: list[str] = []

    for name in candidates:
        src_file = src_dir / name
        if not src_file.exists():
            continue
        dest_file = dest_dir / name
        if dest_file.exists() and not args.force:
            skipped.append(str(dest_file))
            continue
        shutil.copy2(src_file, dest_file)
        copied.append(str(dest_file))

    print(json.dumps({"from": str(src_dir), "to": str(dest_dir), "copied": copied, "skipped": skipped}, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    config = load_config(config_path)
    settings = config["settings"]
    aside_cli = resolve_aside_cli(settings)
    aside_account = resolve_aside_account(settings)
    profile_path = resolve_profile_path(config_path, settings)
    prompt_path = resolve_filter_prompt_path(config_path, settings)
    cal_jobs = load_calendar_jobs(config_path, settings)
    ics_url = os.environ.get("GCALENDAR_ICS_URL", "").strip() or str(settings.get("calendar_ics_url") or "").strip()

    report = {
        "config_path": str(config_path),
        "config_valid": True,
        "profile_file": str(profile_path),
        "profile_exists": profile_path.exists(),
        "filter_prompt_file": str(prompt_path),
        "filter_prompt_exists": prompt_path.exists(),
        "total_sites": len(config["sites"]),
        "enabled_sites": sum(1 for s in config["sites"] if s.get("enabled", False)),
        "aside_cli": aside_cli,
        "aside_cli_exists": bool(aside_cli and Path(aside_cli).exists()),
        "aside_account": aside_account or "(default)",
        "template_exists": DEFAULT_TEMPLATE_PATH.exists(),
        "calendar_jobs_count": len(cal_jobs),
        "calendar_ics_configured": bool(ics_url),
        "llm_provider": settings.get("llm_provider", "openai_compatible"),
        "llm_ready": _resolve_llm_config(settings) is not None,
        "notification_enabled": bool(settings["notification"].get("enabled", False)),
        "notification_provider": settings["notification"].get("provider", "ntfy"),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_render_js(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    config = load_config(config_path)
    settings = config["settings"]
    profile = load_profile(config_path, settings)
    targets = select_targets(config, site_ids=args.site, urls=args.url, profile=profile)
    if not targets:
        print(json.dumps({"batches": [], "message": "활성화된 대상 사이트가 없습니다."}, ensure_ascii=False, indent=2))
        return 0

    batch_size = int(args.batch_size or settings.get("batch_size") or 2)
    batches = chunk_list(targets, batch_size)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    rendered = []
    for idx, batch in enumerate(batches, start=1):
        js = render_batch_js(batch, settings)
        entry: dict[str, Any] = {
            "batch": idx,
            "total_batches": len(batches),
            "site_ids": [t["id"] for t in batch],
            "urls": [t["url"] for t in batch],
        }
        if out_dir:
            js_path = out_dir / f"extract_batch_{idx}.js"
            js_path.write_text(js, encoding="utf-8", newline="\n")
            entry["js_file"] = str(js_path)
        else:
            entry["js"] = js
        rendered.append(entry)

    print(json.dumps({"batches": rendered}, ensure_ascii=False, indent=2))
    return 0


def execute_collect(
    args: argparse.Namespace,
    config: dict[str, Any],
    config_path: Path,
    state_dir: Path,
) -> tuple[int, dict[str, Any] | None]:
    settings = config["settings"]
    last_run_path = state_dir / "last_run.json"

    if args.skip_if_done_today and last_run_path.exists():
        last_run = load_json(last_run_path, default={})
        if isinstance(last_run, dict) and last_run.get("last_run_date") == today_str():
            return 0, {
                "skipped": True,
                "reason": f"오늘({today_str()}) 이미 실행 완료되었습니다.",
                "last_run": last_run,
            }

    profile = load_profile(config_path, settings)
    targets = select_targets(config, site_ids=args.site, urls=args.url, profile=profile)
    if not targets:
        return 0, {
            "skipped": True,
            "reason": "활성화된 대상 사이트가 없습니다. sites.json에 사이트를 추가하거나 enabled를 true로 설정하세요.",
        }

    aside_cli = resolve_aside_cli(settings)
    if not aside_cli or not Path(aside_cli).exists():
        return 1, {"error": "Aside CLI를 찾을 수 없습니다. PATH에 추가하거나 ASIDE_CLI 환경변수를 설정하세요."}

    if args.wait_aside_sec and args.wait_aside_sec > 0:
        ok, msg = wait_for_aside(aside_cli, args.wait_aside_sec)
        if not ok:
            return 2, {"error": f"Aside 연결 대기 시간 초과({args.wait_aside_sec}초): {msg}"}

    batch_size = int(settings.get("batch_size") or 2)
    batches = chunk_list(targets, batch_size)
    all_raw: list[dict[str, Any]] = []
    batch_errors: list[str] = []

    for idx, batch in enumerate(batches, start=1):
        try:
            items = run_aside_batch(batch, settings, args.agent, idx, len(batches))
            all_raw.extend(items)
        except Exception as exc:
            err_msg = str(exc)
            batch_errors.append(f"batch {idx}: {err_msg}")
            for t in batch:
                all_raw.append(
                    {
                        "id": t["id"],
                        "name": t["name"],
                        "category": t["category"],
                        "url": t["url"],
                        "finalUrl": "",
                        "title": "",
                        "text": "",
                        "links": [],
                        "iframeUrls": [],
                        "status": "error",
                        "reason": "",
                        "error": err_msg,
                    }
                )

    processed = process_results(
        all_raw,
        config=config,
        config_path=config_path,
        state_dir=state_dir,
        dry_run=bool(args.dry_run),
        source=f"collect:{args.agent}",
    )
    if batch_errors:
        processed["batch_errors"] = batch_errors
    return 0, processed


def summarize_briefing(
    config: dict[str, Any],
    config_path: Path,
    state_dir: Path,
    input_path: Path | None = None,
    force_notify: bool = False,
) -> dict[str, Any]:
    settings = config["settings"]
    src = input_path or (state_dir / "latest_collect.json")
    if not src.exists():
        raise FileNotFoundError(f"수집 결과 파일을 찾을 수 없습니다: {src}")
    payload = load_json(src)
    if not isinstance(payload, dict):
        raise ValueError(f"수집 결과 형식이 올바르지 않습니다: {src}")

    filter_prompt = load_filter_prompt(config_path, settings)
    calendar_jobs = load_calendar_jobs(config_path, settings)
    llm_md = call_llm_summary(payload, settings, filter_prompt=filter_prompt, calendar_jobs=calendar_jobs)

    markdown = llm_md if llm_md else build_fallback_markdown(payload)
    date_str = str(payload.get("date") or today_str())
    output_dir = resolve_output_dir(config_path, settings)
    output_dir.mkdir(parents=True, exist_ok=True)
    brief_path = output_dir / f"{date_str}_채용브리핑.md"
    brief_path.write_text(markdown, encoding="utf-8", newline="\n")

    obsidian_copied = ""
    obsidian_dir_raw = str(settings.get("obsidian_export_dir") or "").strip()
    if obsidian_dir_raw:
        obsidian_dir = Path(obsidian_dir_raw).expanduser()
        obsidian_dir.mkdir(parents=True, exist_ok=True)
        dest = obsidian_dir / brief_path.name
        shutil.copy2(brief_path, dest)
        obsidian_copied = str(dest)

    notified = False
    notify_detail = ""
    should_notify = force_notify or bool(settings["notification"].get("enabled", False))
    if should_notify:
        summary = payload.get("summary") or {}
        title = f"[채용브리핑] {date_str} 신규 {summary.get('new_links', 0)}건"
        msg = (
            f"성공 {summary.get('extracted', 0)} / 차단 {summary.get('blocked', 0)} / "
            f"오류 {summary.get('error', 0)} / 신규 링크 {summary.get('new_links', 0)}건\n"
            f"저장: {brief_path.name}"
        )
        try:
            notified, notify_detail = send_notification(title, msg, settings)
        except Exception as exc:
            notified, notify_detail = False, f"알림 전송 실패: {type(exc).__name__}"

    return {
        "date": date_str,
        "used_llm": bool(llm_md),
        "briefing_file": str(brief_path),
        "obsidian_file": obsidian_copied,
        "notified": notified,
        "notify_detail": notify_detail,
        "summary": payload.get("summary") or {},
    }


def _slim_output(result: dict[str, Any]) -> dict[str, Any]:
    slim_items = [
        {
            "id": i["id"],
            "name": i["name"],
            "url": i["url"],
            "status": i["status"],
            "reason": i["reason"],
            "error": i["error"],
            "new_links_count": len(i.get("new_links") or []),
            "text_changed": bool(i.get("text_changed")),
            "new_links_preview": (i.get("new_links") or [])[:10],
        }
        for i in result["items"]
    ]
    out = {k: v for k, v in result.items() if k != "items"}
    out["items"] = slim_items
    return out


def cmd_collect(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    state_dir = Path(args.state_dir).resolve()
    config = load_config(config_path)
    code, result = execute_collect(args, config, config_path, state_dir)
    if result is not None:
        print(json.dumps(_slim_output(result) if "items" in result else result, ensure_ascii=False, indent=2))
    return code


def cmd_ingest(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    state_dir = Path(args.state_dir).resolve()
    config = load_config(config_path)
    in_path = Path(args.file).expanduser().resolve()
    if not in_path.exists():
        print(json.dumps({"error": f"입력 파일을 찾을 수 없습니다: {in_path}"}, ensure_ascii=False), file=sys.stderr)
        return 1
    raw_text = in_path.read_text(encoding="utf-8-sig")
    raw_items = parse_marker_json(raw_text)
    result = process_results(
        raw_items,
        config=config,
        config_path=config_path,
        state_dir=state_dir,
        dry_run=bool(args.dry_run),
        source="ingest",
    )
    print(json.dumps(_slim_output(result), ensure_ascii=False, indent=2))
    return 0


def cmd_sync_calendar(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    config = load_config(config_path)
    settings = config["settings"]
    cal_path = resolve_calendar_jobs_path(config_path, settings)
    existing = load_calendar_jobs(config_path, settings)
    incoming: list[dict[str, Any]] = []
    source_used = ""

    if args.gcalendar_json:
        in_path = Path(args.gcalendar_json).expanduser().resolve()
        if not in_path.exists():
            print(json.dumps({"error": f"gcalendar JSON 파일을 찾을 수 없습니다: {in_path}"}, ensure_ascii=False), file=sys.stderr)
            return 1
        raw_events = load_json(in_path, default=[])
        if not isinstance(raw_events, list):
            print(json.dumps({"error": "gcalendar JSON은 배열(list) 형식이어야 합니다."}, ensure_ascii=False), file=sys.stderr)
            return 1
        incoming = extract_job_events_from_gcalendar(raw_events)
        source_used = f"gcalendar:{in_path.name}"
    else:
        ics_url = (
            (args.ics_url or "").strip()
            or os.environ.get("GCALENDAR_ICS_URL", "").strip()
            or str(settings.get("calendar_ics_url") or "").strip()
        )
        if not ics_url:
            print(
                json.dumps(
                    {
                        "error": "동기화 소스가 없습니다. --gcalendar-json <파일> 또는 --ics-url <주소> (또는 sites.json calendar_ics_url / GCALENDAR_ICS_URL)를 지정하세요."
                    },
                    ensure_ascii=False,
                ),
                file=sys.stderr,
            )
            return 1
        req = urllib.request.Request(ics_url, headers={"User-Agent": "AsideJobCollector/2.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            ics_text = resp.read().decode("utf-8", errors="replace")
        incoming = parse_ics_events(ics_text)
        source_used = "ics"

    merged = merge_calendar_jobs(existing, incoming)
    payload = {
        "updated_at": now_iso(),
        "source": source_used,
        "count": len(merged),
        "jobs": merged,
    }
    save_json(cal_path, payload)
    print(
        json.dumps(
            {
                "calendar_jobs_file": str(cal_path),
                "source": source_used,
                "extracted_from_source": len(incoming),
                "total_saved": len(merged),
                "jobs": merged,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_summarize(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    state_dir = Path(args.state_dir).resolve()
    config = load_config(config_path)
    in_path = Path(args.input).expanduser().resolve() if args.input else None
    result = summarize_briefing(config, config_path, state_dir, input_path=in_path, force_notify=bool(args.notify))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    state_dir = Path(args.state_dir).resolve()
    config = load_config(config_path)
    code, collect_result = execute_collect(args, config, config_path, state_dir)
    if code != 0:
        print(json.dumps(collect_result or {"error": "수집 실패"}, ensure_ascii=False, indent=2), file=sys.stderr)
        return code
    if collect_result and collect_result.get("skipped"):
        print(json.dumps(collect_result, ensure_ascii=False, indent=2))
        return 0
    summary_result = summarize_briefing(config, config_path, state_dir, force_notify=bool(args.notify))
    print(
        json.dumps(
            {
                "collect": (collect_result or {}).get("summary", {}),
                "latest_file": (collect_result or {}).get("latest_file", ""),
                "summarize": summary_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    import web_ui

    return int(
        web_ui.run_web_server(
            config_path=Path(args.config).resolve(),
            state_dir=Path(args.state_dir).resolve(),
            host=args.host,
            port=int(args.port),
            open_browser=not bool(args.no_browser),
        )
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Aside 기반 범용 채용공고 자동수집기")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="sites.json 경로")
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR), help="상태 저장 폴더 경로")

    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", aliases=["init"], help="초기 설정 (직무·포지션·고용유형·사이트 선택)")
    p_setup.add_argument("--non-interactive", action="store_true", help="질문 없이 예시 설정으로 생성")
    p_setup.add_argument("--force", action="store_true", help="기존 개인 설정 파일 덮어쓰기")
    p_setup.set_defaults(func=cmd_setup)

    p_web = sub.add_parser("web", help="브라우저에서 마우스로 설정하는 로컬 웹 화면 열기")
    p_web.add_argument("--host", default="127.0.0.1", help="바인드 주소 (기본: 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=8765, help="포트 번호 (기본: 8765, 사용 중이면 자동 배정)")
    p_web.add_argument("--no-browser", action="store_true", help="브라우저 자동 열기 생략")
    p_web.set_defaults(func=cmd_web)

    p_prof = sub.add_parser("profile", help="구직 프로필(직무·포지션·유형·지역·키워드) 관리")
    prof_sub = p_prof.add_subparsers(dest="profile_command", required=True)

    p_prof_show = prof_sub.add_parser("show", help="현재 프로필 조회")
    p_prof_show.set_defaults(func=cmd_profile)

    p_prof_set = prof_sub.add_parser("set", help="프로필 수정 및 filter_prompt.md 자동 갱신")
    p_prof_set.add_argument("--name", default=None)
    p_prof_set.add_argument("--roles", default=None, help="1순위 희망 직무 (쉼표 구분)")
    p_prof_set.add_argument("--secondary-roles", default=None, help="2순위 연관 직무 (쉼표 구분)")
    p_prof_set.add_argument("--industries", default=None, help="1순위 관심 업권 (쉼표 구분)")
    p_prof_set.add_argument("--secondary-industries", default=None, help="2순위 연관 업권 (쉼표 구분)")
    p_prof_set.add_argument("--experience", default=None, help="희망 경력/포지션 (쉼표 구분)")
    p_prof_set.add_argument("--employment", default=None, help="희망 고용형태 (쉼표 구분)")
    p_prof_set.add_argument("--skills", default=None, help="보유 스킬·자격증 (쉼표 구분)")
    p_prof_set.add_argument("--preferred-locations", default=None, help="희망 근무지 (쉼표 구분)")
    p_prof_set.add_argument("--conditional-locations", default=None, help="조건부 근무지 (쉼표 구분)")
    p_prof_set.add_argument("--excluded-locations", default=None, help="제외 근무지 (쉼표 구분)")
    p_prof_set.add_argument("--keywords", default=None, help="검색형 사이트용 키워드 (쉼표 구분)")
    p_prof_set.add_argument("--exclude-rules", default=None, help="제외 규칙 (쉼표 구분)")
    p_prof_set.add_argument("--extra-notes", default=None, help="추가 필터링 메모")
    p_prof_set.add_argument("--no-render-prompt", action="store_true", help="filter_prompt.md 자동 갱신 생략")
    p_prof_set.set_defaults(func=cmd_profile)

    p_prof_render = prof_sub.add_parser("render-prompt", help="profile.json으로 filter_prompt.md 재생성")
    p_prof_render.set_defaults(func=cmd_profile)

    p_list = sub.add_parser("list", help="등록된 채용 사이트 목록 출력")
    p_list.set_defaults(func=cmd_list)

    p_add = sub.add_parser("add", help="채용 사이트 추가 또는 갱신")
    p_add.add_argument("--id", required=True)
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--url", default="")
    p_add.add_argument("--url-template", default="", help="{query} 플레이스홀더를 포함한 검색 URL 템플릿")
    p_add.add_argument("--default-query", default="신입")
    p_add.add_argument("--max-queries", type=int, default=3)
    p_add.add_argument("--category", default="")
    p_add.add_argument("--wait-selector", default="")
    p_add.add_argument("--wait-ms", type=int, default=None)
    p_add.add_argument("--link-filter", default="")
    p_add.add_argument("--notes", default="")
    p_add.add_argument("--disable", action="store_true")
    p_add.set_defaults(func=cmd_add)

    p_rm = sub.add_parser("remove", help="채용 사이트 삭제 또는 비활성화")
    p_rm.add_argument("--id", required=True)
    p_rm.add_argument("--disable", action="store_true")
    p_rm.set_defaults(func=cmd_remove)

    p_en = sub.add_parser("enable", help="채용 사이트 활성화")
    p_en.add_argument("--id", required=True)
    p_en.set_defaults(func=cmd_enable)

    p_dis = sub.add_parser("disable", help="채용 사이트 비활성화")
    p_dis.add_argument("--id", required=True)
    p_dis.set_defaults(func=cmd_disable)

    p_pre = sub.add_parser("presets", help="기본 프리셋 사이트 조회 또는 추가")
    p_pre.add_argument("--add", action="append", default=[], help="추가할 프리셋 사이트 ID")
    p_pre.add_argument("--add-all", action="store_true", help="모든 프리셋 사이트 추가")
    p_pre.set_defaults(func=cmd_presets)

    p_imp = sub.add_parser("import-legacy", help="기존 개인 폴더의 설정 파일을 로컬 전용(.gitignore)으로 복사")
    p_imp.add_argument("--from", dest="src", required=True, help="기존 개인 설정 폴더 경로")
    p_imp.add_argument("--force", action="store_true", help="기존 파일 덮어쓰기")
    p_imp.set_defaults(func=cmd_import_legacy)

    p_chk = sub.add_parser("check", help="실행 환경 및 설정 점검")
    p_chk.set_defaults(func=cmd_check)

    p_cal = sub.add_parser("sync-calendar", help="구글 캘린더(.ics 또는 gcalendar JSON) 채용 공고 동기화")
    p_cal.add_argument("--gcalendar-json", default="", help="gcalendar readonly events --json 출력 파일 경로")
    p_cal.add_argument("--ics-url", default="", help="구글 캘린더 비공개 .ics 주소")
    p_cal.set_defaults(func=cmd_sync_calendar)

    p_rjs = sub.add_parser("render-js", help="Aside REPL용 배치 JS 스크립트 생성")
    p_rjs.add_argument("--site", action="append", default=[])
    p_rjs.add_argument("--url", action="append", default=[])
    p_rjs.add_argument("--batch-size", type=int, default=None)
    p_rjs.add_argument("--out-dir", default="")
    p_rjs.set_defaults(func=cmd_render_js)

    p_col = sub.add_parser("collect", help="Aside CLI로 채용공고 수집")
    p_col.add_argument("--site", action="append", default=[])
    p_col.add_argument("--url", action="append", default=[])
    p_col.add_argument("--agent", default="cli")
    p_col.add_argument("--dry-run", action="store_true")
    p_col.add_argument("--skip-if-done-today", action="store_true")
    p_col.add_argument("--wait-aside-sec", type=int, default=0)
    p_col.set_defaults(func=cmd_collect)

    p_ing = sub.add_parser("ingest", help="외부(Aside MCP repl) 추출 JSON 적재 및 중복제거")
    p_ing.add_argument("--file", required=True)
    p_ing.add_argument("--dry-run", action="store_true")
    p_ing.set_defaults(func=cmd_ingest)

    p_sum = sub.add_parser("summarize", help="수집 결과 브리핑 Markdown 생성 및 알림 발송")
    p_sum.add_argument("--input", default="")
    p_sum.add_argument("--notify", action="store_true")
    p_sum.set_defaults(func=cmd_summarize)

    p_run = sub.add_parser("run", help="collect -> summarize (-> notify) 일괄 실행")
    p_run.add_argument("--site", action="append", default=[])
    p_run.add_argument("--url", action="append", default=[])
    p_run.add_argument("--agent", default="cli")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--skip-if-done-today", action="store_true")
    p_run.add_argument("--wait-aside-sec", type=int, default=0)
    p_run.add_argument("--notify", action="store_true")
    p_run.set_defaults(func=cmd_run)

    return parser


def main() -> int:
    ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
