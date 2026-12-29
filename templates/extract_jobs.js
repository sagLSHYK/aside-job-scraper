// Copyright (C) 2026 Habe
// SPDX-License-Identifier: AGPL-3.0-or-later
// Aside REPL 채용공고 수집 템플릿
// - IIFE 래핑 (persistent REPL에서 배치 연속 실행 시 변수 재선언 충돌 방지)
// - 단일 탭 재사용 (첫 URL openTab, 이후 tab.goto)
// - 항목별 try/catch로 개별 실패 격리
// - 반드시 finally에서 closeTab(tab) 호출 (tab.close() 금지)
// - 차단 우회 로직 없음 (사용자 본인의 로그인 세션만 정상 사용)

await (async () => {
const TARGETS = __TARGETS_JSON__;
const DEFAULT_WAIT_MS = __DEFAULT_WAIT_MS__;
const MAX_TEXT_CHARS = __MAX_TEXT_CHARS__;
const MAX_LINKS = __MAX_LINKS__;

const BLOCK_TITLE_PATTERNS = [
  /access\s*denied/i,
  /just\s*a\s*moment/i,
  /attention\s*required/i,
  /403\s*forbidden/i,
  /forbidden/i,
  /are\s*you\s*a\s*robot/i,
  /captcha/i,
  /security\s*check/i,
  /서비스\s*이용\s*제한/,
  /접근이?\s*차단/,
  /비정상적인\s*접근/,
];

const BLOCK_BODY_PATTERNS = [
  /checking\s*your\s*browser/i,
  /cloudflare/i,
  /please\s*enable\s*javascript\s*and\s*cookies/i,
  /verify\s*you\s*are\s*human/i,
  /access\s*denied/i,
  /403\s*forbidden/i,
  /로그인\s*후\s*이용/,
  /로그인이?\s*필요/,
  /접근\s*권한이?\s*없/,
  /자동화된\s*접근/,
  /비정상적인\s*트래픽/,
];

function classifyStatus(title, text) {
  const cleanTitle = (title || "").trim();
  const cleanText = (text || "").trim();

  if (BLOCK_TITLE_PATTERNS.some((re) => re.test(cleanTitle))) {
    return { status: "blocked", reason: "차단/보안 확인 페이지 타이틀 감지" };
  }

  // 본문이 매우 짧은 경우에만 본문 차단 문구로 단정(정상 공고 내 '로그인 후 지원' 오탐 방지)
  if (cleanText.length < 600 && BLOCK_BODY_PATTERNS.some((re) => re.test(cleanText))) {
    return { status: "blocked", reason: "로그인 필요 또는 차단/보안 확인 문구 감지" };
  }

  if (cleanText.length < 50) {
    return { status: "blocked", reason: "본문이 너무 짧음 (50자 미만, 동적 로딩 미완료 또는 빈 응답 가능)" };
  }

  return { status: "extracted", reason: "" };
}

async function extractPage(tab, target) {
  if (target.wait_selector) {
    try {
      await tab.waitForSelector(target.wait_selector, { timeout: 12000 });
    } catch (_) {
      // 선택자 대기 타임아웃이어도 현재 DOM 추출을 계속 시도
    }
  }

  const waitMs = Number(target.wait_ms) > 0 ? Number(target.wait_ms) : DEFAULT_WAIT_MS;
  await sleep(waitMs);

  const raw = await tab.evaluate(
    ({ maxTextChars, maxLinks, linkFilterRegex }) => {
      const title = document.title || "";
      const finalUrl = location.href || "";

      const bodyText = ((document.body && document.body.innerText) || "")
        .replace(/\r/g, "")
        .replace(/[ \t]+\n/g, "\n")
        .replace(/\n{3,}/g, "\n\n")
        .trim()
        .slice(0, maxTextChars);

      let filterRe = null;
      if (linkFilterRegex) {
        try {
          filterRe = new RegExp(linkFilterRegex, "i");
        } catch (_) {
          filterRe = null;
        }
      }

      const seen = new Set();
      const allVisibleLinks = [];
      const contentLinks = [];
      const anchors = Array.from(document.querySelectorAll("a[href]"));
      for (const a of anchors) {
        const targetArr = filterRe ? allVisibleLinks : contentLinks;
        if (filterRe && allVisibleLinks.length >= maxLinks) break;
        const href = (a.href || "").trim();
        if (!href || !/^https?:\/\//i.test(href)) continue;
        if (seen.has(href)) continue;

        const rect = a.getBoundingClientRect();
        const style = window.getComputedStyle(a);
        const visible =
          style.display !== "none" &&
          style.visibility !== "hidden" &&
          (rect.width > 0 || rect.height > 0);
        if (!visible) continue;

        const text = (a.innerText || a.textContent || a.getAttribute("aria-label") || a.getAttribute("title") || "")
          .replace(/\s+/g, " ")
          .trim()
          .slice(0, 200);

        if (filterRe) {
          if (!filterRe.test(href) && !filterRe.test(text)) continue;
          seen.add(href);
          allVisibleLinks.push({ text, href });
          continue;
        }

        seen.add(href);
        if (allVisibleLinks.length < maxLinks) {
          allVisibleLinks.push({ text, href });
        }
        // 정규식 미지정 시 상단 메뉴/내비게이션/꼬리말 잡링크를 우선 제외
        if (!a.closest("header, nav, footer") && targetArr.length < maxLinks) {
          targetArr.push({ text, href });
        }
      }

      const links = filterRe ? allVisibleLinks : (contentLinks.length > 0 ? contentLinks : allVisibleLinks);

      const iframeSet = new Set();
      const iframeUrls = [];
      for (const iframe of Array.from(document.querySelectorAll("iframe[src]"))) {
        const src = (iframe.src || "").trim();
        if (!src || !/^https?:\/\//i.test(src) || iframeSet.has(src)) continue;
        iframeSet.add(src);
        iframeUrls.push(src);
      }

      return { title, finalUrl, text: bodyText, links, iframeUrls };
    },
    {
      maxTextChars: MAX_TEXT_CHARS,
      maxLinks: MAX_LINKS,
      linkFilterRegex: target.link_filter_regex || "",
    }
  );

  const check = classifyStatus(raw.title, raw.text);
  return {
    id: target.id || "",
    name: target.name || target.url,
    category: target.category || "",
    url: target.url,
    finalUrl: raw.finalUrl,
    title: raw.title,
    text: raw.text,
    links: raw.links,
    iframeUrls: raw.iframeUrls,
    status: check.status,
    reason: check.reason,
    error: "",
  };
}

const RESULTS = [];

if (Array.isArray(TARGETS) && TARGETS.length > 0) {
  const tab = await openTab(TARGETS[0].url, { waitUntil: "interactive" });
  try {
    for (let i = 0; i < TARGETS.length; i++) {
      const target = TARGETS[i];
      try {
        if (i > 0) {
          await tab.goto(target.url, { waitUntil: "interactive" });
        }
        const item = await extractPage(tab, target);
        RESULTS.push(item);
      } catch (e) {
        RESULTS.push({
          id: target.id || "",
          name: target.name || target.url,
          category: target.category || "",
          url: target.url,
          finalUrl: "",
          title: "",
          text: "",
          links: [],
          iframeUrls: [],
          status: "error",
          reason: "",
          error: (e && e.message) ? String(e.message) : String(e),
        });
      }
    }
  } finally {
    await closeTab(tab);
  }
}

console.log("___JOB_SCRAPER_JSON_START___");
console.log(JSON.stringify(RESULTS));
console.log("___JOB_SCRAPER_JSON_END___");
})();
