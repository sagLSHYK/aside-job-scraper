# aside-job-scraper

### **문과 친화, 컴맹 친화 프로그램 툴!!!**
채용 공고 사이트를 하나하나 돌아다니며 확인하기 너무 힘들어서 제미나이 Tasks에 수집을 시켜봤더니, 대부분의 채용 사이트가 AI의 직접 접근을 막아두었더라고요.
취준 자체도 충분히 힘든데 공고까지 언제 하나하나 다 찾아봅니까? 한 번에 싹 모아서 한눈에 싹 봐야죠!
**본 프로그램은 Aside 브라우저의 사용을 전제합니다. 설치하지 않으면 작동하지 않습니다.**

Aside 브라우저 세션을 이용해 **사용자가 직접 등록한 채용 페이지**의 공고를 수집·중복 제거하고, **내 직무·포지션·고용형태·지역 기준(`profile.json`)**에 맞춰 AI 브리핑을 생성하는 범용 채용공고 자동수집기입니다.

> GitHub를 써봤거나 코딩에 익숙한 분들은 **[2번(검은 창/터미널)](#2-검은-창cmd--터미널-직접-열어서-쓰는-법-선택)**으로 바로 넘어가셔도 됩니다.

---

## 1. 깃허브 처음 쓰는 분을 위한 3분 시작 가이드 (명령어 안 쳐도 됩니다!)

개발을 전혀 모르셔도, 검은 화면(CMD)에 명령어를 치지 않아도 괜찮습니다. 아래 순서대로 **클릭과 더블클릭만** 하시면 됩니다.

### 0단계: 준비물 설치
1. **Aside 브라우저(또는 확장 프로그램)** 설치 및 실행 (**필수**)
   - 본 프로그램은 사용자 본인의 Aside 브라우저 세션을 통해 페이지를 읽습니다.
   - 설치하지 않거나 실행하지 않으면 작동하지 않습니다.
2. **Python 3.9 이상** 설치 (**필수**): https://www.python.org/downloads/
   - **Windows 사용자 필독**: 설치 첫 화면 맨 아래에 있는 **`Add python.exe to PATH`** 체크박스를 **반드시 체크**한 뒤 `Install Now`를 누르세요!

### 꼭 읽어주세요: 수집 범위의 한계와 AI 선택 가이드
이 프로그램은 사이트 부담과 차단 위험을 줄이기 위해 **등록한 주소의 첫 페이지 1장만** 가볍게 읽습니다.
- 화면 글자 **최대 4,000자**, 링크 **최대 50개**, `{query}` 검색 키워드 **최대 3개**까지만 수집합니다 (무한 스크롤·전체 페이지 크롤링 안 함).
- 그래서 AI 없이 그냥 돌리면 "새로 뜬 링크 목록"만 뽑아줍니다. **제대로 걸러진 표로 보려면 웬만하면 AI를 붙여 쓰는 것을 강력 추천합니다!**

| 어떤 AI를 써야 하나요? | 추천도 | 헷갈리지 마세요! (핵심 구분) |
|---|---|---|
| **① PC 설치형 AI 에이전트**<br>Google **Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Hermes**, **OpenClaw** | **가장 추천** | 스마트폰·브라우저로 들어가는 **제미나이 웹/앱(`gemini.google.com`)이 아닙니다!**<br>내 PC 파일과 Aside를 직접 다룰 수 있는 **Google Antigravity** (또는 Claude Code·Codex 등)를 써야 `"채용공고 시작해"` 한마디로 수집·상세 확인·표 정리가 끝납니다. ([6번 참고](#6-ai-에이전트-연동)) |
| **② API 키 연결** (`run-collector.bat` 자동 AI 요약)<br>**Gemini API**, **OpenAI API (GPT)** | 추천 | **API 키란?** 평소 채팅창 대신, 이 프로그램이 AI 서버에 직접 요약을 부탁할 때 쓰는 **전용 비밀번호(열쇠)**입니다.<br>`GEMINI_API_KEY`(Google AI Studio 발급) 또는 `OPENAI_API_KEY`를 환경변수로 넣어두면 `run-collector.bat` 더블클릭만으로 AI 브리핑 표가 생성됩니다. |
| **③ 평소 쓰는 AI 웹/앱**<br>제미나이 웹/앱, ChatGPT 웹/앱, 클로드 웹/앱 | 수동 가능 | 웹/앱 채팅창은 내 PC의 Aside를 **직접 조종할 수 없습니다.**<br>`run-collector.bat`으로 먼저 수집한 뒤, 폴더의 `state/latest_collect.json` 파일과 설정 화면에서 복사한 `filter_prompt.md`를 채팅창에 직접 올려서 표로 정리해 달라고 하면 됩니다. |

### 1단계: 파일 내려받기 (`Download ZIP`)
1. 이 GitHub 페이지 오른쪽 위 초록색 **`<> Code`** 버튼을 클릭합니다.
2. **`Download ZIP`**을 눌러 내려받습니다.
3. 내려받은 압축 파일을 **바탕화면이나 문서 폴더 등 원하는 곳에 압축을 풉니다.**
   - *압축을 풀지 않고 안쪽에서 바로 실행하면 작동하지 않습니다.*

### 2단계: 설정 화면 열기 (더블클릭 한 번!)
- **Windows**: 폴더 안의 **`open-settings.bat`** 을 더블클릭합니다.
  - 파란색 **"Windows의 PC 보호"** 창이 뜨면 `추가 정보` → `실행`을 누르시면 됩니다.
  - 인터넷 브라우저가 자동으로 열리며 **한국어 설정 화면**이 나타납니다.
- **macOS**: **`open-settings.command`** 를 더블클릭합니다.
  - 처음 실행 시 보안 안내가 뜨면 파일을 우클릭 → `열기`를 선택하세요.

브라우저 설정 화면에서 마우스로 아래 2가지만 채우면 끝입니다!
1. **내 구직 조건 설정**: 희망 경력/포지션(체크박스), 고용형태(체크박스), 희망 직무, 업권, 스킬·자격증, 지역, 검색 키워드 입력 → **`저장하고 AI 필터 기준 만들기`** 클릭
2. **모니터링할 채용 사이트 추가**: 원하는 채용 페이지 주소를 붙여넣고 **`사이트 추가`** 클릭
   - 검색 결과 주소를 넣을 때 검색어 자리에 `{query}`를 적으면 내 검색 키워드로 자동 확장됩니다.
   - 예시: `https://jobs.example.com/search?q={query}`

### 3단계: 공고 수집 & 결과 보기
- **방법 A**: 설정 화면 오른쪽 위의 **`지금 수집 & 브리핑 실행`** 버튼 클릭
- **방법 B (Windows)**: 폴더 안의 **`run-collector.bat`** 더블클릭
- 수집이 끝나면 폴더 안에 새로 생긴 **`output/YYYY-MM-DD_채용브리핑.md`** 파일에 결과가 저장됩니다. (메모장·VS Code·Obsidian 등으로 열 수 있습니다.)

> **팁**: AI 없이 실행하면 새로 감지된 링크 목록만 기본 Markdown으로 저장됩니다(상단 메뉴·꼬리말 링크는 자동 제외 시도). 내 조건에 맞는 표로 깔끔하게 보려면 위 **AI 선택 가이드**의 **① AI 에이전트(Google Antigravity·Claude Code·Codex 등)** 또는 **② `GEMINI_API_KEY` / `OPENAI_API_KEY`**, 아니면 **③ 설정 화면 `복사하기`(`filter_prompt.md`) + `state/latest_collect.json`을 웹 채팅창에 업로드**해 사용하세요.

---

## 2. 검은 창(CMD / 터미널) 직접 열어서 쓰는 법 (선택)

명령어로 직접 다루고 싶거나 AI 에이전트와 연동할 때 사용하세요.

### 폴더에서 검은 창 여는 가장 쉬운 방법
- **Windows**: 압축을 푼 폴더를 연 뒤, 위쪽 **주소창을 클릭 → `cmd` 입력 → Enter**
- **macOS**: 압축을 푼 폴더를 우클릭 → **`폴더에서 새로운 터미널 열기`**

### 자주 쓰는 명령어
```bash
# 1) 브라우저 설정 화면 열기
python job_collector.py web

# 2) 또는 검은 창에서 대화형 초기 설정
python job_collector.py setup

# 3) 기본 예시 파일만 빠르게 생성
python job_collector.py setup --non-interactive

# 4) 환경 점검 (Aside CLI/계정, 프로필, 프롬프트, LLM 키 확인)
python job_collector.py check

# 5) 모니터링할 채용 페이지 직접 추가 (가상 예시 URL)
python job_collector.py add --id "example-careers" --name "예시 기업 채용" --category "자사채용" --url "https://careers.example.com/jobs" --link-filter "/jobs/"
python job_collector.py add --id "example-search" --name "예시 검색 포털" --category "채용포털" --url-template "https://jobs.example.com/search?q={query}" --default-query "신입" --max-queries 3

# 6) 수집 실행 및 브리핑 생성 (API 키 미설정 시 기본 Markdown 요약으로 자동 폴백)
python job_collector.py collect --agent cli
python job_collector.py summarize
```

> Windows에서 `python` 명령이 Microsoft Store로 연결되면 `py -3`을 대신 사용하세요.

---

## 3. 명령어로 직무·포지션·고용형태 바꾸기

```bash
# 현재 프로필 확인
python job_collector.py profile show

# 직무·경력·고용형태·업권·스킬·지역·검색 키워드 수정 (filter_prompt.md 자동 재생성)
python job_collector.py profile set \
  --roles "프론트엔드 개발,웹 개발" \
  --experience "신입,인턴,경력 무관" \
  --employment "정규직,채용연계형 인턴" \
  --industries "IT/플랫폼,스타트업" \
  --skills "TypeScript,React,Next.js" \
  --preferred-locations "서울 전체,판교/분당" \
  --conditional-locations "인천,수원" \
  --excluded-locations "비수도권" \
  --keywords "프론트엔드 신입,React 인턴"

# profile.json을 직접 수정한 뒤 filter_prompt.md만 재생성
python job_collector.py profile render-prompt
```

사이트 켜기/끄기/삭제:
```bash
python job_collector.py list
python job_collector.py enable --id "example-careers"
python job_collector.py disable --id "example-careers"
python job_collector.py remove --id "example-careers"
```

---

## 4. 배포용 파일 vs 개인용 파일 분리

| 구분 | 파일/폴더 | Git 추적 |
|---|---|---|
| **배포용 (공통)** | `job_collector.py`, `web_ui.py`, `open-settings.bat`, `run-collector.bat`, `open-settings.command`, `templates/`, `skills/`, `integrations/`, `AGENTS.md`, `*.example.*`, `LICENSE`, `CONTRIBUTING.md`, `.github/`, `README.md`, `tests/` | 포함 |
| **개인용 (로컬)** | `sites.json`, `profile.json`, `filter_prompt.md`, `calendar_jobs.json`, `.env`, `state/`, `output/`, `tmp/` | 제외 (`.gitignore`) |

기존에 다른 폴더에서 쓰던 개인 설정(`sites.json`, `filter_prompt.md`, `calendar_jobs.json`)을 원본 수정 없이 로컬 전용으로 가져오고 싶다면 아래 보조 명령을 직접 실행할 수 있습니다.

```bash
python job_collector.py import-legacy --from "/path/to/old-folder"
```

---

## 5. 환경변수 (선택)

| 변수명 | 설명 |
|---|---|
| `ASIDE_JOB_SCRAPER_HOME` | 개인 설정(`sites.json`, `profile.json`, `state/` 등)을 저장할 별도 폴더 경로 |
| `ASIDE_CLI` | `aside` 실행 파일 경로 (`PATH` 및 OS 표준 경로 자동 탐색보다 우선) |
| `ASIDE_ACCOUNT` | Aside 계정 ID (비어 있으면 기본 계정 사용) |
| `OPENAI_API_KEY` / `LLM_API_KEY` | `summarize`의 GPT / OpenAI 호환 API 요약 호출용 키 |
| `GEMINI_API_KEY` | `summarize`의 Gemini API 요약 호출용 키 (기본값에서도 자동 감지, `llm_provider: "gemini"` 지정 가능) |
| `NVIDIA_API_KEY` | `llm_provider: "nvidia_nim"` 사용 시 API 키 |
| `GCALENDAR_ICS_URL` | `sync-calendar`용 구글 캘린더 비공개 `.ics` 주소 |

---

## 6. AI 에이전트 연동

| 에이전트 | 가이드 | 실행 방식 |
|---|---|---|
| Antigravity | [integrations/antigravity.md](integrations/antigravity.md) | Aside MCP (`render-js` → `repl` → `ingest`) 또는 CLI |
| Hermes | [integrations/hermes.md](integrations/hermes.md) | `collect --agent hermes` |
| OpenClaw | [integrations/openclaw.md](integrations/openclaw.md) | `collect --agent openclaw` / `run --notify` |
| Claude (Code/Web) | [integrations/claude.md](integrations/claude.md) | Aside MCP, Bash CLI, 또는 파일 업로드 |
| ChatGPT / Codex CLI | [integrations/chatgpt-codex.md](integrations/chatgpt-codex.md) | `AGENTS.md` 기반 `collect --agent codex` / 웹 업로드 |
| 공용 스킬 원문 | [skills/aside-job-scraper/SKILL.md](skills/aside-job-scraper/SKILL.md) | Agent Skills 표준 포맷 |

---

## 7. 테스트

```bash
python -m py_compile job_collector.py web_ui.py
python -m unittest discover -s tests -v
```

---

## 8. 면책 조항 (Disclaimer) 및 이용 원칙

- 본 프로젝트는 사용자가 **직접 등록한 공개 웹페이지 또는 본인 로그인 세션이 적용된 페이지**의 텍스트·링크를 개인적으로 정리하기 위한 범용 도구입니다. **특정 채용 사이트를 기본 포함하거나 수집 대상으로 지정하지 않습니다.**
- 대상 웹사이트의 **이용약관(Terms of Service), 저작권, `robots.txt` 및 적정 요청 빈도**를 준수할 책임은 전적으로 사용자에게 있습니다.
- 차단 우회(User-Agent 스푸핑, 프록시 회전, CAPTCHA/보안 확인 우회 등) 기능은 제공하지 않으며, 로그인이 풀리거나 차단된 페이지는 그대로 중단·보고됩니다.
- 본 소프트웨어는 어떠한 명시적·묵시적 보증 없이 **"있는 그대로(AS-IS)"** 제공됩니다. 사용 결과로 발생한 문제에 대해 제작자는 책임을 지지 않습니다.

---

## 9. 피드백 및 기여 (Feedback & Contributing)

- 개인 이메일은 공개하지 않습니다. 모든 버그 제보·기능 제안·피드백은 이 저장소의 **GitHub Issues**를 통해 남겨 주세요.
- 코드 수정 제안은 저장소를 Fork한 뒤 **Pull Request(PR)**로 보내 주세요. 검토 및 승인 후 반영됩니다.
- 보안 관련 문제는 저장소의 **GitHub Security Advisories**(비공개 제보) 기능을 이용해 주세요.
- 자세한 기준은 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고해 주세요.

---

## 10. 라이선스 (License)

이 프로젝트는 **GNU Affero General Public License v3.0 (AGPL-3.0)**에 따라 배포됩니다. 전문은 [LICENSE](LICENSE) 파일에서 확인할 수 있습니다.

- 수정하거나 재배포하는 경우, 그리고 수정된 버전을 **네트워크/웹 서비스 형태로 타인에게 제공하는 경우에도** AGPL-3.0 조건에 따라 수정된 소스코드 전체를 동일한 라이선스로 공개해야 합니다.
- 수정해서 배포할 때는 **원저작자(`Habe`)와 원본 저장소**를 함께 표시해 주시면 감사하겠습니다. (이는 별도의 법적 제한을 추가하는 문구가 아닌 출처 표기 안내입니다.)
