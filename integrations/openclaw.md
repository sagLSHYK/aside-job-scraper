# OpenClaw 연동 가이드

## 1. 스킬 등록
OpenClaw는 표준 `SKILL.md` 포맷과 `AGENTS.md`를 지원합니다.

1. 이 저장소를 로컬에 내려받습니다.
   ```bash
   git clone <repo-url> aside-job-scraper
   cd aside-job-scraper
   python job_collector.py setup
   ```
2. `skills/aside-job-scraper/SKILL.md`를 OpenClaw 스킬 디렉터리(예: `~/.openclaw/skills/aside-job-scraper/SKILL.md` 또는 워크스페이스 `skills/` 폴더)에 복사합니다.

## 2. 실행 방식
OpenClaw에서 아래처럼 요청하거나 스케줄 작업으로 등록합니다.
- `"aside-job-scraper로 채용공고 수집하고 요약해줘"`
- CLI 직접 호출:
  ```bash
  python "<repo_dir>/job_collector.py" collect --agent openclaw
  ```
- OpenClaw 자체가 브리핑을 정리하지 않고 스크립트로 자동 요약+알림까지 처리하려면:
  ```bash
  python "<repo_dir>/job_collector.py" run --agent openclaw --notify
  ```

## 3. 팁
- 개인 설정을 코드 저장소와 분리하려면 `ASIDE_JOB_SCRAPER_HOME` 환경변수에 별도 폴더를 지정하세요.
- `sites.json`의 `notification` 설정(`ntfy`, `telegram`, `discord`)을 켜면 새 공고 요약을 메신저/푸시 알림으로 받을 수 있습니다.
