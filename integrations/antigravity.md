# Antigravity 연동 가이드

## 1. 스킬 설치
이 저장소의 `skills/aside-job-scraper/SKILL.md`를 Antigravity 스킬 폴더로 복사합니다.

- **Windows (PowerShell)**:
  ```powershell
  New-Item -ItemType Directory -Force "$HOME\.gemini\config\skills\aside-job-scraper-v2" | Out-Null
  Copy-Item ".\skills\aside-job-scraper\SKILL.md" "$HOME\.gemini\config\skills\aside-job-scraper-v2\SKILL.md"
  ```
- **macOS / Linux**:
  ```bash
  mkdir -p ~/.gemini/config/skills/aside-job-scraper-v2
  cp ./skills/aside-job-scraper/SKILL.md ~/.gemini/config/skills/aside-job-scraper-v2/SKILL.md
  ```

> **기존 개인용 스킬을 그대로 유지하고 싶다면**: 위처럼 별도 폴더 이름(`aside-job-scraper-v2`)으로 두거나, `ASIDE_JOB_SCRAPER_HOME` 환경변수로 기존 개인 설정 폴더를 지정해 두 환경을 분리할 수 있습니다.

## 2. 실행 방법
Aside 브라우저(Chrome)와 Aside MCP가 연결된 상태에서 채팅으로 요청합니다.
- `"채용공고 시작해"` → `browser_profiles` 확인 → `render-js` → Aside MCP `repl` → `ingest` → `filter_prompt.md` 기준 브리핑
- `"직무 조건을 프론트엔드 신입/인턴으로 바꿔줘"` → `profile set` 실행 및 `filter_prompt.md` 자동 갱신
- `"이 사이트 채용 리스트에 추가해줘 https://..."` → `add` 실행

## 3. 참고
- Windows 샌드박스에서 bare `python`이 Store 별칭으로 잡히면 `py -3` 또는 실제 Python 실행 경로를 사용하세요.
- `aside` MCP를 쓸 수 없는 환경에서는 `python job_collector.py collect --agent antigravity` CLI 경로로 대체 실행할 수 있습니다.
