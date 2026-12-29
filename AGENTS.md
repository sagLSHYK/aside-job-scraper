# AGENTS.md — aside-job-scraper

이 저장소는 Aside 브라우저 세션을 활용하는 **범용 채용공고 자동수집기**입니다.

## 핵심 규칙
- 배포용 예시(`*.example.*`)와 개인 설정(`sites.json`, `profile.json`, `filter_prompt.md`, `calendar_jobs.json`, `state/`, `output/`)을 분리 유지합니다. 개인 파일이나 API 키·토큰·웹훅·ICS URL은 절대 커밋하지 않습니다.
- 차단 우회(UA 스푸핑, 프록시, CAPTCHA 우회)는 사용하지 않습니다.
- Python 3 표준 라이브러리 전용입니다(`pip install` 불필요).

## 자주 쓰는 명령
```bash
# 초기 설정 (대화형 / 비대화형)
python job_collector.py setup
python job_collector.py setup --non-interactive

# 환경 점검
python job_collector.py check

# 직무·포지션·고용형태·지역·검색 키워드 수정 (filter_prompt.md 자동 갱신)
python job_collector.py profile show
python job_collector.py profile set --roles "직무1,직무2" --experience "신입,인턴" --employment "정규직,계약직" --keywords "키워드1,키워드2"

# 사이트 관리 (기본 목록은 빈 배열 `[]`, 직접 추가)
python job_collector.py list
python job_collector.py add --id "slug" --name "사이트명" --url "https://careers.example.com/jobs" --category "분류"
python job_collector.py add --id "slug-q" --name "검색 사이트" --url-template "https://jobs.example.com/search?q={query}" --category "채용포털"
python job_collector.py enable --id "slug"
python job_collector.py disable --id "slug"
python job_collector.py remove --id "slug"

# 수집 & 적재 & 요약
python job_collector.py render-js --out-dir tmp/js
python job_collector.py ingest --file tmp/merged.json
python job_collector.py collect --agent codex
python job_collector.py summarize
```

## 에이전트 작업 흐름
1. 상세 절차는 [skills/aside-job-scraper/SKILL.md](skills/aside-job-scraper/SKILL.md)를 따릅니다.
2. Aside MCP가 연결되어 있으면 `render-js` → MCP `repl` → `ingest` 경로를, 연결되어 있지 않으면 `collect --agent <에이전트명>` CLI 경로를 사용합니다.
3. 필터링은 `filter_prompt.md`를 읽고 수행하며, 데이터에 없는 정보는 추측하지 말고 `"원문 확인 필요"`로 표기합니다.
