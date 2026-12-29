#!/usr/bin/env python3
# Copyright (C) 2026 Habe
# SPDX-License-Identifier: AGPL-3.0-or-later
"""aside-job-scraper 초보자용 로컬 웹 설정 화면 (Python 표준 라이브러리 전용).

터미널 명령어 없이 브라우저에서 마우스로 직무·포지션·고용형태·지역·검색 키워드와
채용 사이트 목록을 설정하고, 수집·브리핑까지 실행할 수 있습니다.
기본적으로 127.0.0.1(내 컴퓨터 내부)에만 열리며 CSRF 토큰을 검증합니다.
"""
from __future__ import annotations

import argparse
import html
import json
import secrets
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import job_collector as jc

MAX_BODY_BYTES = 2 * 1024 * 1024


def _ensure_config_data(config_path: Path) -> dict[str, Any]:
    if config_path.exists():
        return jc.load_config(config_path)
    example = jc.load_json(jc.EXAMPLE_SITES_PATH, default=jc.DEFAULT_CONFIG)
    if not isinstance(example, dict):
        example = dict(jc.DEFAULT_CONFIG)
    example["settings"] = jc.merge_settings(example)
    example.setdefault("keywords", {"include": [], "exclude": []})
    if not isinstance(example.get("sites"), list):
        example["sites"] = []
    return example


def _ensure_profile_data(config_path: Path, settings: dict[str, Any]) -> dict[str, Any]:
    profile_path = jc.resolve_profile_path(config_path, settings)
    if profile_path.exists():
        return jc.normalize_profile(jc.load_json(profile_path, default=jc.DEFAULT_PROFILE))
    example = jc.load_json(jc.EXAMPLE_PROFILE_PATH, default=jc.DEFAULT_PROFILE)
    return jc.normalize_profile(example)


def _persist_config_if_missing(config_path: Path, config: dict[str, Any]) -> None:
    if not config_path.exists():
        jc.save_json(config_path, config)


def build_state_payload(config_path: Path, state_dir: Path) -> dict[str, Any]:
    config = _ensure_config_data(config_path)
    settings = config["settings"]
    profile = _ensure_profile_data(config_path, settings)
    profile_path = jc.resolve_profile_path(config_path, settings)
    prompt_path = jc.resolve_filter_prompt_path(config_path, settings)
    output_dir = jc.resolve_output_dir(config_path, settings)
    aside_cli = jc.resolve_aside_cli(settings)
    aside_account = jc.resolve_aside_account(settings)
    cal_jobs = jc.load_calendar_jobs(config_path, settings)

    if prompt_path.exists():
        filter_prompt = prompt_path.read_text(encoding="utf-8", errors="replace")
    else:
        filter_prompt = jc.render_filter_prompt_from_profile(profile)

    sites = config.get("sites", [])
    return {
        "paths": {
            "config": str(config_path.resolve()),
            "profile": str(profile_path.resolve()),
            "filter_prompt": str(prompt_path.resolve()),
            "output_dir": str(output_dir.resolve()),
            "state_dir": str(state_dir.resolve()),
        },
        "check": {
            "config_exists": config_path.exists(),
            "profile_exists": profile_path.exists(),
            "filter_prompt_exists": prompt_path.exists(),
            "aside_cli": aside_cli,
            "aside_cli_exists": bool(aside_cli and Path(aside_cli).exists()),
            "aside_account": aside_account or "(기본 계정)",
            "total_sites": len(sites),
            "enabled_sites": sum(1 for s in sites if isinstance(s, dict) and s.get("enabled", False)),
            "calendar_jobs_count": len(cal_jobs),
            "llm_ready": jc._resolve_llm_config(settings) is not None,
        },
        "profile": profile,
        "sites": sites,
        "filter_prompt": filter_prompt,
    }


def _to_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        return jc.parse_csv_list(val)
    return []


def _to_lines_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        return [ln.strip() for ln in val.splitlines() if ln.strip()]
    return []


def _render_html_page(csrf_token: str) -> str:
    safe_token = html.escape(csrf_token, quote=True)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>aside-job-scraper 설정</title>
  <style>
    :root {{
      --bg: #f6f8fb;
      --card: #ffffff;
      --text: #18212f;
      --muted: #5a6678;
      --line: #d9e1ec;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --ok-bg: #e7f7ee;
      --ok-fg: #0f6b3a;
      --warn-bg: #fff4e5;
      --warn-fg: #9a4f00;
      --danger: #dc2626;
      --danger-bg: #feecec;
      --radius: 12px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Malgun Gothic", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    .wrap {{
      max-width: 960px;
      margin: 0 auto;
      padding: 24px 16px 64px;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 18px;
    }}
    h1 {{
      margin: 0;
      font-size: 22px;
      letter-spacing: -0.02em;
    }}
    .subtitle {{
      margin: 4px 0 0;
      color: var(--muted);
      font-size: 14px;
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    button {{
      appearance: none;
      border: 1px solid var(--line);
      background: var(--card);
      color: var(--text);
      padding: 9px 14px;
      border-radius: 8px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }}
    button:hover {{ background: #f0f4f9; }}
    button.primary {{
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }}
    button.primary:hover {{ background: var(--primary-hover); }}
    button.danger {{
      color: var(--danger);
      border-color: #f3c2c2;
      background: var(--danger-bg);
    }}
    button:disabled {{ opacity: 0.6; cursor: not-allowed; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      padding: 20px;
      margin-bottom: 18px;
      box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
    }}
    .card h2 {{
      margin: 0 0 6px;
      font-size: 18px;
    }}
    .hint {{
      margin: 0 0 14px;
      color: var(--muted);
      font-size: 13px;
    }}
    .status-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 8px;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      background: #edf1f7;
      color: var(--text);
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }}
    .full {{ grid-column: 1 / -1; }}
    @media (max-width: 720px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
    label.field {{
      display: block;
      font-size: 13px;
      font-weight: 600;
      margin-bottom: 5px;
    }}
    input[type="text"], input[type="url"], input[type="number"], textarea {{
      width: 100%;
      padding: 9px 11px;
      border: 1px solid var(--line);
      border-radius: 8px;
      font-size: 14px;
      font-family: inherit;
      color: var(--text);
      background: #fff;
    }}
    textarea {{ resize: vertical; min-height: 76px; }}
    .checks {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
      margin-bottom: 8px;
      padding: 8px 10px;
      background: #f9fbfe;
      border: 1px solid var(--line);
      border-radius: 8px;
    }}
    .checks label {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 13px;
      cursor: pointer;
    }}
    details {{
      margin-top: 10px;
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 10px 12px;
      background: #fafcff;
    }}
    summary {{
      cursor: pointer;
      font-size: 13px;
      font-weight: 600;
      color: var(--muted);
    }}
    .site-list {{
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 14px;
    }}
    .site-item {{
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: #fff;
    }}
    .site-item.disabled {{ opacity: 0.68; background: #f8fafc; }}
    .site-meta {{ min-width: 240px; flex: 1; }}
    .site-title {{ font-weight: 700; font-size: 15px; }}
    .site-url {{ font-size: 12px; color: var(--muted); word-break: break-all; margin-top: 2px; }}
    .tag {{
      display: inline-block;
      font-size: 11px;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 6px;
      background: #eef2ff;
      color: #3730a3;
      margin-left: 6px;
      vertical-align: middle;
    }}
    .tag.off {{ background: #e5e7eb; color: #4b5563; }}
    .empty {{
      padding: 18px;
      text-align: center;
      color: var(--muted);
      border: 1px dashed var(--line);
      border-radius: 10px;
      font-size: 14px;
    }}
    pre {{
      background: #0f172a;
      color: #e2e8f0;
      padding: 14px;
      border-radius: 10px;
      overflow: auto;
      max-height: 360px;
      font-size: 12px;
      white-space: pre-wrap;
      margin: 0;
    }}
    .toast {{
      position: fixed;
      right: 18px;
      bottom: 18px;
      max-width: 380px;
      padding: 12px 16px;
      border-radius: 10px;
      color: #fff;
      background: #18212f;
      font-size: 14px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
      display: none;
      z-index: 999;
    }}
    .toast.show {{ display: block; }}
    .toast.ok {{ background: #0f6b3a; }}
    .toast.err {{ background: #b91c1c; }}
    #collect-result {{
      margin-top: 12px;
      padding: 10px 12px;
      border-radius: 8px;
      background: #f4f7fb;
      border: 1px solid var(--line);
      font-size: 13px;
      white-space: pre-wrap;
      display: none;
    }}
    .small-path {{
      font-size: 12px;
      color: var(--muted);
      margin-top: 8px;
      word-break: break-all;
    }}
  </style>
</head>
<body data-csrf="{safe_token}">
  <div class="wrap">
    <header>
      <div>
        <h1>aside-job-scraper 설정 화면</h1>
        <p class="subtitle">명령어 없이 마우스로 구직 조건과 모니터링할 채용 페이지를 설정합니다. (이 화면은 내 컴퓨터에서만 열립니다)</p>
      </div>
      <div class="actions">
        <button type="button" id="btn-refresh">상태 새로고침</button>
        <button type="button" class="primary" id="btn-collect">지금 수집 &amp; 브리핑 실행</button>
      </div>
    </header>

    <section class="card">
      <h2>현재 상태</h2>
      <div class="status-row" id="status-badges"></div>
      <div class="small-path" id="paths-info"></div>
      <div id="collect-result"></div>
    </section>

    <section class="card">
      <h2>1. 내 구직 조건 설정 (profile.json)</h2>
      <p class="hint">저장하면 <code>profile.json</code>과 AI 필터 기준 파일(<code>filter_prompt.md</code>)이 자동으로 만들어집니다.</p>
      <form id="profile-form">
        <div class="grid">
          <div class="full">
            <label class="field" for="p-name">프로필 이름</label>
            <input type="text" id="p-name" placeholder="예: 2027 상반기 신입 지원 프로필" />
          </div>

          <div class="full">
            <label class="field">희망 경력 / 포지션</label>
            <div class="checks" id="exp-checks"></div>
            <input type="text" id="p-exp-extra" placeholder="직접 추가할 항목이 있으면 쉼표(,)로 구분 (예: 석사 신입, 연구원)" />
          </div>

          <div class="full">
            <label class="field">희망 고용형태</label>
            <div class="checks" id="emp-checks"></div>
            <input type="text" id="p-emp-extra" placeholder="직접 추가할 항목이 있으면 쉼표(,)로 구분 (예: 병역특례, 프리랜서)" />
          </div>

          <div>
            <label class="field" for="p-roles">핵심 희망 직무 (쉼표 구분)</label>
            <input type="text" id="p-roles" placeholder="예: 백엔드 개발, 데이터 분석" />
          </div>
          <div>
            <label class="field" for="p-industries">1순위 관심 업권 (쉼표 구분)</label>
            <input type="text" id="p-industries" placeholder="예: IT/플랫폼, 소프트웨어" />
          </div>

          <div>
            <label class="field" for="p-sec-roles">2순위 연관 직무 (쉼표 구분)</label>
            <input type="text" id="p-sec-roles" placeholder="예: 서비스 기획, PM/PO" />
          </div>
          <div>
            <label class="field" for="p-sec-industries">2순위 연관 업권 (쉼표 구분)</label>
            <input type="text" id="p-sec-industries" placeholder="예: 커머스, 일반 기업" />
          </div>

          <div>
            <label class="field" for="p-skills">보유 스킬 · 자격증 (쉼표 구분)</label>
            <input type="text" id="p-skills" placeholder="예: Python, SQL, Git" />
          </div>
          <div>
            <label class="field" for="p-keywords">검색형 사이트용 키워드 (쉼표 구분)</label>
            <input type="text" id="p-keywords" placeholder="예: 백엔드 신입, 데이터 분석 신입" />
          </div>

          <div>
            <label class="field" for="p-loc-pref">희망 근무지 — 우선 포함 (쉼표 구분)</label>
            <input type="text" id="p-loc-pref" placeholder="예: 서울 전체, 판교/분당" />
          </div>
          <div>
            <label class="field" for="p-loc-cond">조건부 근무지 — 통근 부담 표시 (쉼표 구분)</label>
            <input type="text" id="p-loc-cond" placeholder="예: 인천, 수원/용인" />
          </div>

          <div class="full">
            <label class="field" for="p-loc-excl">제외 근무지 (쉼표 구분)</label>
            <input type="text" id="p-loc-excl" placeholder="예: 비수도권" />
          </div>

          <div class="full">
            <label class="field" for="p-exclude-rules">제외 규칙 (한 줄에 하나씩)</label>
            <textarea id="p-exclude-rules"></textarea>
          </div>

          <div class="full">
            <label class="field" for="p-notes">추가 메모 (선택)</label>
            <textarea id="p-notes" placeholder="AI가 참고했으면 하는 추가 조건을 적어 주세요."></textarea>
          </div>
        </div>
        <div style="margin-top: 14px;">
          <button type="submit" class="primary" id="btn-save-profile">저장하고 AI 필터 기준 만들기</button>
        </div>
      </form>
    </section>

    <section class="card">
      <h2>2. 모니터링할 채용 사이트 관리 (sites.json)</h2>
      <p class="hint">
        원하는 채용 페이지 주소를 직접 붙여넣으세요. (기본 목록은 면책 및 범용성 유지를 위해 비어 있습니다)<br />
        검색 결과 주소를 넣을 때 검색어 자리에 <code>{{query}}</code>를 적으면 위에서 입력한 검색 키워드로 자동 확장됩니다.
        예: <code>https://jobs.example.com/search?q={{query}}</code>
      </p>

      <form id="site-form">
        <div class="grid">
          <div>
            <label class="field" for="s-name">사이트 이름 *</label>
            <input type="text" id="s-name" required placeholder="예: 예시 기업 채용" />
          </div>
          <div>
            <label class="field" for="s-category">분류 (선택)</label>
            <input type="text" id="s-category" placeholder="예: 자사채용, 채용포털" />
          </div>
          <div class="full">
            <label class="field" for="s-url">채용 페이지 주소 URL *</label>
            <input type="url" id="s-url" required placeholder="https://careers.example.com/jobs 또는 https://jobs.example.com/search?q={{query}}" />
          </div>
        </div>

        <details>
          <summary>고급 옵션 (몰라도 그대로 두셔도 됩니다)</summary>
          <div class="grid" style="margin-top: 10px;">
            <div>
              <label class="field" for="s-id">사이트 ID (비워두면 자동 생성)</label>
              <input type="text" id="s-id" placeholder="예: example-careers" />
            </div>
            <div>
              <label class="field" for="s-regex">공고 링크 필터 정규식</label>
              <input type="text" id="s-regex" placeholder="예: /jobs/" />
            </div>
            <div>
              <label class="field" for="s-wait">로딩 대기 시간 (밀리초)</label>
              <input type="number" id="s-wait" min="500" step="500" value="2500" />
            </div>
            <div>
              <label class="field" for="s-maxq">검색 키워드 최대 개수 ({{query}} 전용)</label>
              <input type="number" id="s-maxq" min="1" max="10" value="3" />
            </div>
            <div class="full">
              <label class="field" for="s-notes">메모</label>
              <input type="text" id="s-notes" placeholder="예: 로그인 상태 유지 필요" />
            </div>
          </div>
        </details>

        <div style="margin-top: 12px;">
          <button type="submit" class="primary">사이트 추가</button>
        </div>
      </form>

      <div class="site-list" id="site-list"></div>
    </section>

    <section class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
        <h2 style="margin:0;">3. AI 필터 기준 미리보기 (filter_prompt.md)</h2>
        <button type="button" id="btn-copy-prompt">복사하기</button>
      </div>
      <p class="hint">AI 에이전트(Antigravity, Hermes, OpenClaw, Claude, ChatGPT 등)에 그대로 붙여넣어 쓰는 필터 기준입니다.</p>
      <pre id="prompt-preview"></pre>
    </section>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    const CSRF = document.body.dataset.csrf || "";
    const EXP_PRESETS = ["신입", "인턴", "경력 무관", "경력 1~3년", "경력 3년 이상"];
    const EMP_PRESETS = ["정규직", "채용연계형 인턴", "체험형 인턴", "계약직", "파트타임"];

    function showToast(msg, kind = "ok") {{
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.className = "toast show " + kind;
      clearTimeout(window.__toastTimer);
      window.__toastTimer = setTimeout(() => {{ el.className = "toast"; }}, 3600);
    }}

    function splitCsv(text) {{
      return (text || "").split(/[,;\\n]+/).map((s) => s.trim()).filter(Boolean);
    }}

    function splitLines(text) {{
      return (text || "").split(/\\r?\\n/).map((s) => s.trim()).filter(Boolean);
    }}

    function renderCheckboxes(containerId, presets, selectedValues, extraInputId) {{
      const box = document.getElementById(containerId);
      box.innerHTML = "";
      const selectedSet = new Set(selectedValues || []);
      const extras = (selectedValues || []).filter((v) => !presets.includes(v));
      presets.forEach((item) => {{
        const label = document.createElement("label");
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.value = item;
        cb.checked = selectedSet.has(item);
        label.appendChild(cb);
        label.appendChild(document.createTextNode(item));
        box.appendChild(label);
      }});
      document.getElementById(extraInputId).value = extras.join(", ");
    }}

    function readCheckboxes(containerId, extraInputId) {{
      const checked = Array.from(document.querySelectorAll("#" + containerId + " input[type=checkbox]:checked")).map((c) => c.value);
      const extras = splitCsv(document.getElementById(extraInputId).value);
      return Array.from(new Set([...checked, ...extras]));
    }}

    function makeBadge(text, cls) {{
      const span = document.createElement("span");
      span.className = "badge " + (cls || "");
      span.textContent = text;
      return span;
    }}

    async function apiGet(path) {{
      const res = await fetch(path);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "요청 실패 (" + res.status + ")");
      return data;
    }}

    async function apiPost(path, body) {{
      const res = await fetch(path, {{
        method: "POST",
        headers: {{
          "Content-Type": "application/json",
          "X-CSRF-Token": CSRF,
        }},
        body: JSON.stringify(body || {{}}),
      }});
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "요청 실패 (" + res.status + ")");
      return data;
    }}

    function renderState(state) {{
      const chk = state.check || {{}};
      const badges = document.getElementById("status-badges");
      badges.innerHTML = "";
      badges.appendChild(makeBadge(
        chk.aside_cli_exists ? "Aside CLI 감지됨" : "Aside CLI 미감지 (설치·PATH 확인)",
        chk.aside_cli_exists ? "ok" : "warn"
      ));
      badges.appendChild(makeBadge(
        chk.profile_exists ? "프로필 저장됨" : "프로필 저장 전",
        chk.profile_exists ? "ok" : "warn"
      ));
      badges.appendChild(makeBadge(
        "등록 사이트 " + (chk.total_sites || 0) + "곳 (활성 " + (chk.enabled_sites || 0) + "곳)",
        (chk.enabled_sites || 0) > 0 ? "ok" : "warn"
      ));
      badges.appendChild(makeBadge(
        chk.llm_ready ? "AI 요약 API 키 있음" : "AI 요약: 기본 요약 폴백",
        ""
      ));

      const p = state.paths || {{}};
      document.getElementById("paths-info").textContent =
        "설정 폴더: " + (p.config || "") + " | 브리핑 저장 폴더: " + (p.output_dir || "");

      const prof = state.profile || {{}};
      document.getElementById("p-name").value = prof.profile_name || "";
      renderCheckboxes("exp-checks", EXP_PRESETS, prof.experience_levels || [], "p-exp-extra");
      renderCheckboxes("emp-checks", EMP_PRESETS, prof.employment_types || [], "p-emp-extra");
      document.getElementById("p-roles").value = (prof.target_roles || []).join(", ");
      document.getElementById("p-industries").value = (prof.primary_industries || []).join(", ");
      document.getElementById("p-sec-roles").value = (prof.secondary_roles || []).join(", ");
      document.getElementById("p-sec-industries").value = (prof.secondary_industries || []).join(", ");
      document.getElementById("p-skills").value = (prof.skills_and_certs || []).join(", ");
      document.getElementById("p-keywords").value = (prof.search_keywords || []).join(", ");
      const locs = prof.locations || {{}};
      document.getElementById("p-loc-pref").value = (locs.preferred || []).join(", ");
      document.getElementById("p-loc-cond").value = (locs.conditional || []).join(", ");
      document.getElementById("p-loc-excl").value = (locs.excluded || []).join(", ");
      document.getElementById("p-exclude-rules").value = (prof.exclude_rules || []).join("\\n");
      document.getElementById("p-notes").value = prof.extra_notes || "";

      const list = document.getElementById("site-list");
      list.innerHTML = "";
      const sites = state.sites || [];
      if (sites.length === 0) {{
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "등록된 채용 사이트가 없습니다. 위 입력칸에 모니터링할 주소를 추가해 주세요.";
        list.appendChild(empty);
      }} else {{
        sites.forEach((s) => {{
          const row = document.createElement("div");
          row.className = "site-item" + (s.enabled ? "" : " disabled");

          const meta = document.createElement("div");
          meta.className = "site-meta";

          const title = document.createElement("div");
          title.className = "site-title";
          title.textContent = s.name || s.id;
          const tag = document.createElement("span");
          tag.className = "tag" + (s.enabled ? "" : " off");
          tag.textContent = s.enabled ? "켜짐" : "꺼짐";
          title.appendChild(tag);
          if (s.url_template) {{
            const qt = document.createElement("span");
            qt.className = "tag";
            qt.textContent = "키워드 검색";
            title.appendChild(qt);
          }}
          meta.appendChild(title);

          const urlEl = document.createElement("div");
          urlEl.className = "site-url";
          urlEl.textContent = (s.url_template || s.url || "") + (s.category ? " · " + s.category : "") + " (ID: " + s.id + ")";
          meta.appendChild(urlEl);

          const btns = document.createElement("div");
          btns.className = "actions";

          const toggleBtn = document.createElement("button");
          toggleBtn.type = "button";
          toggleBtn.textContent = s.enabled ? "끄기" : "켜기";
          toggleBtn.addEventListener("click", async () => {{
            try {{
              await apiPost("/api/sites/toggle", {{ id: s.id, enabled: !s.enabled }});
              await loadState();
              showToast((s.name || s.id) + " 상태를 변경했습니다.");
            }} catch (err) {{
              showToast(err.message, "err");
            }}
          }});

          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "danger";
          delBtn.textContent = "삭제";
          delBtn.addEventListener("click", async () => {{
            if (!confirm("'" + (s.name || s.id) + "' 사이트를 삭제할까요?")) return;
            try {{
              await apiPost("/api/sites/delete", {{ id: s.id }});
              await loadState();
              showToast("사이트를 삭제했습니다.");
            }} catch (err) {{
              showToast(err.message, "err");
            }}
          }});

          btns.appendChild(toggleBtn);
          btns.appendChild(delBtn);
          row.appendChild(meta);
          row.appendChild(btns);
          list.appendChild(row);
        }});
      }}

      document.getElementById("prompt-preview").textContent = state.filter_prompt || "";
    }}

    async function loadState() {{
      const state = await apiGet("/api/state");
      renderState(state);
    }}

    document.getElementById("btn-refresh").addEventListener("click", async () => {{
      try {{
        await loadState();
        showToast("상태를 새로고침했습니다.");
      }} catch (err) {{
        showToast(err.message, "err");
      }}
    }});

    document.getElementById("profile-form").addEventListener("submit", async (e) => {{
      e.preventDefault();
      try {{
        const payload = {{
          profile_name: document.getElementById("p-name").value.trim(),
          experience_levels: readCheckboxes("exp-checks", "p-exp-extra"),
          employment_types: readCheckboxes("emp-checks", "p-emp-extra"),
          target_roles: splitCsv(document.getElementById("p-roles").value),
          primary_industries: splitCsv(document.getElementById("p-industries").value),
          secondary_roles: splitCsv(document.getElementById("p-sec-roles").value),
          secondary_industries: splitCsv(document.getElementById("p-sec-industries").value),
          skills_and_certs: splitCsv(document.getElementById("p-skills").value),
          search_keywords: splitCsv(document.getElementById("p-keywords").value),
          locations: {{
            preferred: splitCsv(document.getElementById("p-loc-pref").value),
            conditional: splitCsv(document.getElementById("p-loc-cond").value),
            excluded: splitCsv(document.getElementById("p-loc-excl").value),
          }},
          exclude_rules: splitLines(document.getElementById("p-exclude-rules").value),
          extra_notes: document.getElementById("p-notes").value.trim(),
        }};
        await apiPost("/api/profile", payload);
        await loadState();
        showToast("프로필과 filter_prompt.md를 저장했습니다!");
      }} catch (err) {{
        showToast(err.message, "err");
      }}
    }});

    document.getElementById("site-form").addEventListener("submit", async (e) => {{
      e.preventDefault();
      try {{
        const payload = {{
          id: document.getElementById("s-id").value.trim(),
          name: document.getElementById("s-name").value.trim(),
          category: document.getElementById("s-category").value.trim(),
          url: document.getElementById("s-url").value.trim(),
          link_filter_regex: document.getElementById("s-regex").value.trim(),
          wait_ms: Number(document.getElementById("s-wait").value || 2500),
          max_queries: Number(document.getElementById("s-maxq").value || 3),
          notes: document.getElementById("s-notes").value.trim(),
        }};
        await apiPost("/api/sites/add", payload);
        document.getElementById("site-form").reset();
        document.getElementById("s-wait").value = "2500";
        document.getElementById("s-maxq").value = "3";
        await loadState();
        showToast("사이트를 추가했습니다!");
      }} catch (err) {{
        showToast(err.message, "err");
      }}
    }});

    document.getElementById("btn-copy-prompt").addEventListener("click", async () => {{
      try {{
        const text = document.getElementById("prompt-preview").textContent || "";
        await navigator.clipboard.writeText(text);
        showToast("AI 필터 기준을 클립보드에 복사했습니다!");
      }} catch (err) {{
        showToast("복사에 실패했습니다. 직접 선택해 복사해 주세요.", "err");
      }}
    }});

    document.getElementById("btn-collect").addEventListener("click", async () => {{
      const btn = document.getElementById("btn-collect");
      const box = document.getElementById("collect-result");
      btn.disabled = true;
      btn.textContent = "수집 실행 중...";
      box.style.display = "block";
      box.textContent = "Aside 브라우저로 채용 페이지를 확인하고 있습니다. 잠시만 기다려 주세요...";
      try {{
        const res = await apiPost("/api/collect", {{}});
        if (res.skipped) {{
          box.textContent = "건너뜀: " + (res.reason || "");
          showToast(res.reason || "수집을 건너뛰었습니다.", "err");
        }} else if (res.error) {{
          box.textContent = "오류: " + res.error;
          showToast(res.error, "err");
        }} else {{
          const s = res.collect || {{}};
          const sum = res.summarize || {{}};
          box.textContent =
            "수집 완료! 성공 " + (s.extracted || 0) + "개 / 차단 " + (s.blocked || 0) +
            "개 / 오류 " + (s.error || 0) + "개 / 신규 링크 " + (s.new_links || 0) + "건\\n" +
            "브리핑 파일: " + (sum.briefing_file || "");
          showToast("수집 및 브리핑 생성이 끝났습니다!");
        }}
        await loadState();
      }} catch (err) {{
        box.textContent = "오류: " + err.message;
        showToast(err.message, "err");
      }} finally {{
        btn.disabled = false;
        btn.textContent = "지금 수집 & 브리핑 실행";
      }}
    }});

    loadState().catch((err) => showToast(err.message, "err"));
  </script>
</body>
</html>
"""


def _make_handler(config_path: Path, state_dir: Path, csrf_token: str) -> type[BaseHTTPRequestHandler]:
    page_bytes = _render_html_page(csrf_token).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length_raw = self.headers.get("Content-Length", "0")
            try:
                length = int(length_raw)
            except ValueError as exc:
                raise ValueError("잘못된 Content-Length 헤더입니다.") from exc
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError("요청 크기가 허용 범위를 벗어났습니다.")
            if length == 0:
                return {}
            body = self.rfile.read(length).decode("utf-8", errors="replace")
            parsed = json.loads(body)
            if not isinstance(parsed, dict):
                raise ValueError("JSON 객체 형식이 필요합니다.")
            return parsed

        def _verify_csrf(self) -> bool:
            token = (self.headers.get("X-CSRF-Token") or "").strip()
            return bool(token) and secrets.compare_digest(token, csrf_token)

        def do_GET(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route == "/":
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(page_bytes)
                return

            if route == "/api/state":
                try:
                    self._send_json(HTTPStatus.OK, build_state_payload(config_path, state_dir))
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "찾을 수 없는 경로입니다."})

        def do_POST(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if not self._verify_csrf():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "보안 토큰(CSRF)이 유효하지 않습니다. 페이지를 새로고침해 주세요."})
                return

            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            try:
                if route == "/api/profile":
                    config = _ensure_config_data(config_path)
                    _persist_config_if_missing(config_path, config)
                    settings = config["settings"]
                    profile_path = jc.resolve_profile_path(config_path, settings)
                    prompt_path = jc.resolve_filter_prompt_path(config_path, settings)
                    locs_in = body.get("locations") if isinstance(body.get("locations"), dict) else {}
                    profile = jc.normalize_profile(
                        {
                            "profile_name": str(body.get("profile_name") or "").strip(),
                            "experience_levels": _to_str_list(body.get("experience_levels")),
                            "employment_types": _to_str_list(body.get("employment_types")),
                            "target_roles": _to_str_list(body.get("target_roles")),
                            "primary_industries": _to_str_list(body.get("primary_industries")),
                            "secondary_roles": _to_str_list(body.get("secondary_roles")),
                            "secondary_industries": _to_str_list(body.get("secondary_industries")),
                            "skills_and_certs": _to_str_list(body.get("skills_and_certs")),
                            "locations": {
                                "preferred": _to_str_list(locs_in.get("preferred")),
                                "conditional": _to_str_list(locs_in.get("conditional")),
                                "excluded": _to_str_list(locs_in.get("excluded")),
                            },
                            "search_keywords": _to_str_list(body.get("search_keywords")),
                            "exclude_rules": _to_lines_list(body.get("exclude_rules")),
                            "extra_notes": str(body.get("extra_notes") or "").strip(),
                        }
                    )
                    jc.save_profile(profile_path, profile)
                    rendered = jc.render_filter_prompt_from_profile(profile)
                    prompt_path.parent.mkdir(parents=True, exist_ok=True)
                    prompt_path.write_text(rendered, encoding="utf-8", newline="\n")
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "profile_file": str(profile_path),
                            "filter_prompt_file": str(prompt_path),
                        },
                    )
                    return

                if route == "/api/sites/add":
                    raw_url = str(body.get("url") or body.get("url_template") or "").strip()
                    name = str(body.get("name") or "").strip()
                    if not raw_url:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "채용 페이지 URL을 입력해 주세요."})
                        return
                    if not (raw_url.startswith("http://") or raw_url.startswith("https://")):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "URL은 http:// 또는 https:// 로 시작해야 합니다."})
                        return

                    config = _ensure_config_data(config_path)
                    default_wait = int(config["settings"].get("wait_ms") or 2500)
                    sid = str(body.get("id") or "").strip() or jc.url_to_site_id(raw_url)
                    try:
                        wait_ms = max(500, int(body.get("wait_ms") or default_wait))
                    except (TypeError, ValueError):
                        wait_ms = default_wait
                    try:
                        max_queries = max(1, min(10, int(body.get("max_queries") or 3)))
                    except (TypeError, ValueError):
                        max_queries = 3

                    entry: dict[str, Any] = {
                        "id": sid,
                        "name": name or sid,
                        "category": str(body.get("category") or "").strip(),
                        "enabled": True,
                        "wait_selector": str(body.get("wait_selector") or "").strip(),
                        "wait_ms": wait_ms,
                        "link_filter_regex": str(body.get("link_filter_regex") or "").strip(),
                        "notes": str(body.get("notes") or "").strip(),
                    }
                    if "{query}" in raw_url:
                        entry["url_template"] = raw_url
                        entry["default_query"] = str(body.get("default_query") or "신입").strip() or "신입"
                        entry["max_queries"] = max_queries
                    else:
                        entry["url"] = raw_url

                    sites = config.get("sites", [])
                    action = "added"
                    for i, existing in enumerate(sites):
                        if isinstance(existing, dict) and existing.get("id") == sid:
                            sites[i] = entry
                            action = "updated"
                            break
                    else:
                        sites.append(entry)
                    config["sites"] = sites
                    jc.save_json(config_path, config)
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": action, "site": entry})
                    return

                if route == "/api/sites/toggle":
                    sid = str(body.get("id") or "").strip()
                    enabled = bool(body.get("enabled", False))
                    if not sid:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "사이트 ID가 필요합니다."})
                        return
                    config = _ensure_config_data(config_path)
                    for existing in config.get("sites", []):
                        if isinstance(existing, dict) and existing.get("id") == sid:
                            existing["enabled"] = enabled
                            jc.save_json(config_path, config)
                            self._send_json(HTTPStatus.OK, {"ok": True, "id": sid, "enabled": enabled})
                            return
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"사이트를 찾을 수 없습니다: {sid}"})
                    return

                if route == "/api/sites/delete":
                    sid = str(body.get("id") or "").strip()
                    if not sid:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "사이트 ID가 필요합니다."})
                        return
                    config = _ensure_config_data(config_path)
                    sites = config.get("sites", [])
                    for i, existing in enumerate(sites):
                        if isinstance(existing, dict) and existing.get("id") == sid:
                            sites.pop(i)
                            config["sites"] = sites
                            jc.save_json(config_path, config)
                            self._send_json(HTTPStatus.OK, {"ok": True, "id": sid})
                            return
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"사이트를 찾을 수 없습니다: {sid}"})
                    return

                if route == "/api/collect":
                    if not config_path.exists():
                        self._send_json(
                            HTTPStatus.OK,
                            {"skipped": True, "reason": "먼저 프로필을 저장하거나 채용 사이트를 추가해 주세요."},
                        )
                        return
                    config = jc.load_config(config_path)
                    ns = argparse.Namespace(
                        site=[],
                        url=[],
                        agent="web-ui",
                        dry_run=False,
                        skip_if_done_today=False,
                        wait_aside_sec=0,
                    )
                    code, collect_res = jc.execute_collect(ns, config, config_path, state_dir)
                    if code != 0:
                        self._send_json(HTTPStatus.OK, collect_res or {"error": "수집에 실패했습니다."})
                        return
                    if collect_res and collect_res.get("skipped"):
                        self._send_json(HTTPStatus.OK, collect_res)
                        return
                    summary_res = jc.summarize_briefing(config, config_path, state_dir, force_notify=False)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "collect": (collect_res or {}).get("summary", {}),
                            "summarize": summary_res,
                        },
                    )
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "찾을 수 없는 API 경로입니다."})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    return Handler


def create_server(
    config_path: Path,
    state_dir: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> tuple[ThreadingHTTPServer, str]:
    csrf_token = secrets.token_urlsafe(24)
    handler = _make_handler(config_path.resolve(), state_dir.resolve(), csrf_token)
    try:
        server = ThreadingHTTPServer((host, port), handler)
    except OSError:
        if port == 0:
            raise
        server = ThreadingHTTPServer((host, 0), handler)
    return server, csrf_token


def run_web_server(
    config_path: Path,
    state_dir: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    server, _ = create_server(config_path, state_dir, host=host, port=port)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}/"
    print("=" * 56)
    print("  aside-job-scraper 설정 화면이 실행되었습니다.")
    print(f"  브라우저 주소: {url}")
    print("  종료하려면 이 창을 닫거나 Ctrl + C 를 누르세요.")
    print("=" * 56)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n설정 화면을 종료합니다.")
    finally:
        server.server_close()
    return 0
