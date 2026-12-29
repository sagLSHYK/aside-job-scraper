---
name: aside-job-scraper
version: 2.0.0
description: "Aside 브라우저 세션을 이용해 여러 채용 사이트의 공고를 수집·중복 제거하고, 사용자 프로필(profile.json)과 필터 기준(filter_prompt.md)에 맞춰 브리핑을 생성합니다. 직무·포지션·고용형태 변경 및 채용 사이트 추가/관리를 지원합니다."
---

# Aside 채용공고 자동수집기 (공용 Agent Skill)

사용자가 **`"채용공고 시작해"`**, **`"공고 긁어와"`**, **`"채용 사이트 추가"`**, **`"직무 조건 바꿔줘"`**, **`"이 채용 링크 읽어줘"`** 등을 요청할 때 활성화합니다.
Antigravity, Hermes, OpenClaw, Claude Code, Codex(ChatGPT) 등 여러 에이전트가 동일한 `sites.json`, `profile.json`, `filter_prompt.md`, `state/seen_jobs.json`을 공유합니다.

## 경로 규칙

- 저장소 루트를 `<repo_dir>`로 둡니다(현재 작업 디렉터리 또는 이 스킬을 설치할 때 지정한 경로).
- 개인 설정 분리 환경변수를 쓸 경우 `ASIDE_JOB_SCRAPER_HOME`을 별도 개인 폴더로 지정합니다.
- 모든 명령은 `<repo_dir>/job_collector.py`를 기준으로 실행하며 Python 3.9+ 표준 라이브러리만 사용합니다.
- Windows에서 `python`이 별칭(Microsoft Store)에 걸리면 `py -3` 또는 실제 Python 실행 파일 경로를 사용합니다.

## 0. 초기 설정 확인 (처음 사용하는 사용자)

1. 아래 명령으로 설정 파일 상태를 점검합니다:
   ```bash
   python "<repo_dir>/job_collector.py" check
   ```
2. `sites.json` 또는 `profile.json`이 없으면 사용자에게 아래 항목을 대화로 물어봅니다:
   - 핵심 희망 직무 (예: 백엔드 개발, 마케팅, 데이터 분석)
   - 희망 경력/포지션 (예: 신입, 인턴, 경력 무관, 경력 1~3년)
   - 희망 고용형태 (예: 정규직, 채용연계형 인턴, 체험형 인턴, 계약직)
   - 1순위/2순위 관심 업권 및 연관 직무
   - 보유 스킬·자격증
   - 희망/조건부/제외 근무지
   - 검색형 사이트(`{query}` URL 템플릿)에 사용할 키워드
   - 모니터링할 채용 페이지 URL (기본 설정은 빈 목록 `[]`이므로 사용자가 직접 제공해야 함)
3. 답변을 받으면 초기화·프로필 반영 및 사이트 등록을 실행합니다:
   ```bash
   python "<repo_dir>/job_collector.py" setup --non-interactive
   python "<repo_dir>/job_collector.py" profile set --roles "..." --experience "..." --employment "..." --industries "..." --skills "..." --preferred-locations "..." --conditional-locations "..." --excluded-locations "..." --keywords "..."
   python "<repo_dir>/job_collector.py" add --id "example-careers" --name "예시 채용 페이지" --url "https://careers.example.com/jobs" --category "직접추가"
   ```
   (터미널에서 직접 입력하려면 `python "<repo_dir>/job_collector.py" setup` 대화형 마법사를 안내합니다.)

## 1. 수집 실행 절차

### 선택 A: Aside MCP가 연결된 에이전트 (Antigravity, Claude Code 등)
1. `aside` MCP의 `browser_profiles`를 호출해 브라우저 연결 상태(`connected: true`)를 확인합니다. 연결되지 않았으면 Aside/Chrome 실행을 안내합니다.
2. 배치 JS를 생성합니다(단건 URL이면 `--url "https://..."` 추가):
   ```bash
   python "<repo_dir>/job_collector.py" render-js --out-dir "<tmp_dir>"
   ```
3. 생성된 `extract_batch_*.js` 파일 내용을 각각 읽어 Aside MCP `repl` 도구로 실행합니다.
4. 출력된 JSON 배열(또는 `___JOB_SCRAPER_JSON_START___` ~ `___JOB_SCRAPER_JSON_END___` 구간)을 하나의 배열로 합쳐 `<merged.json>`에 저장한 뒤 적재·중복 제거를 실행합니다:
   ```bash
   python "<repo_dir>/job_collector.py" ingest --file "<merged.json>"
   ```

### 선택 B: Aside CLI를 직접 호출하는 에이전트 (Hermes, OpenClaw, Codex, 터미널)
```bash
python "<repo_dir>/job_collector.py" collect --agent <agent_name>
```
(예: `--agent hermes`, `--agent openclaw`, `--agent codex`. 단건 URL이면 `--url "https://..."` 추가.)
`ASIDE_CLI` 또는 `ASIDE_ACCOUNT` 환경변수가 있으면 우선 사용하며, 비어 있으면 `PATH`와 OS 표준 경로에서 자동 탐색합니다.

### (선택) 캘린더 중복 제외 동기화
구글 캘린더 도구 또는 `.ics` URL이 설정돼 있으면 수집 전 아래 명령으로 `calendar_jobs.json`을 최신화합니다:
```bash
python "<repo_dir>/job_collector.py" sync-calendar --gcalendar-json "<events.json>"
# 또는
python "<repo_dir>/job_collector.py" sync-calendar --ics-url "<ics_url>"
```

## 2. 필터링 및 브리핑 작성

1. `<repo_dir>/filter_prompt.md`와 `<repo_dir>/calendar_jobs.json`(있을 경우), `<repo_dir>/state/latest_collect.json`을 함께 읽습니다.
2. `filter_prompt.md`에 정의된 **[그룹 A: 1순위 관심 업권·직무] / [그룹 B: 2순위 추천 공고]**, 필수 제외 조건, 애매한 항목 처리 원칙(`"원문 확인 필요"`), 7열 Markdown 표 형식을 정확히 준수합니다.
3. 유망해 보이지만 경력 요건·근무지·마감일이 불명확한 후보(최대 3~5건)가 직접 URL을 갖고 있으면 해당 상세 페이지만 추가 열람해 판별합니다.
4. 결과를 `<repo_dir>/output/YYYY-MM-DD_채용브리핑.md`에 저장하고 사용자에게 요약해 전달합니다.
5. 에이전트가 직접 요약하지 않고 스크립트로 브리핑을 생성하려면 `python "<repo_dir>/job_collector.py" summarize`를 실행합니다(`OPENAI_API_KEY` 등 미설정 시 기본 Markdown으로 자동 폴백).

## 3. 직무·포지션·고용형태 변경

사용자가 조건 변경을 요청하면 `profile set`으로 갱신합니다(`filter_prompt.md`가 자동 재생성됩니다):
```bash
python "<repo_dir>/job_collector.py" profile show
python "<repo_dir>/job_collector.py" profile set --roles "프론트엔드,풀스택" --experience "신입,인턴" --employment "정규직,채용연계형 인턴" --keywords "프론트엔드 신입,리액트 신입"
```

## 4. 채용 사이트 추가 / 비활성화 / 삭제

기본 제공 사이트는 비어 있으며(`sites: []`), 사용자가 직접 등록해 사용합니다.

```bash
# 등록 목록 확인
python "<repo_dir>/job_collector.py" list

# 일반 URL 사이트 추가 (가상 예시)
python "<repo_dir>/job_collector.py" add --id "example-careers" --name "예시 기업 채용" --category "자사채용" --url "https://careers.example.com/jobs" --link-filter "/jobs/" --notes "직접 추가"

# 검색어({query}) 자동 확장 사이트 추가 (가상 예시)
python "<repo_dir>/job_collector.py" add --id "example-search" --name "예시 포털 검색" --category "채용포털" --url-template "https://jobs.example.com/search?q={query}" --default-query "신입" --max-queries 3 --link-filter "/job/"

# 활성 / 비활성 / 삭제
python "<repo_dir>/job_collector.py" enable --id "example-careers"
python "<repo_dir>/job_collector.py" disable --id "example-careers"
python "<repo_dir>/job_collector.py" remove --id "example-careers"
```

## 주의사항

- 차단 우회 기법(UA 스푸핑, 프록시, CAPTCHA 우회 등)은 사용하지 않습니다. 사용자 본인의 정상 브라우저 세션만 활용합니다.
- 각 채용 사이트의 이용약관을 준수하고 과도한 반복 요청을 피합니다.
- API 키, 토큰, 캘린더 `.ics` URL, 알림 웹훅 URL은 절대 출력하거나 커밋하지 않습니다.
- 개인 설정(`sites.json`, `profile.json`, `filter_prompt.md`, `calendar_jobs.json`)과 수집 결과(`state/`, `output/`)는 `.gitignore`로 배포용 파일과 분리 유지합니다.
