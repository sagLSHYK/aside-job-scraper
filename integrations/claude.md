# Claude (Claude Code / Claude Desktop) 연동 가이드

## 1. Claude Code에서 사용
이 저장소 디렉터리에서 Claude Code를 실행하거나, `skills/aside-job-scraper/SKILL.md`를 프로젝트/전역 스킬 폴더로 복사합니다.

```bash
# 전역 스킬 폴더 예시
mkdir -p ~/.claude/skills/aside-job-scraper
cp ./skills/aside-job-scraper/SKILL.md ~/.claude/skills/aside-job-scraper/SKILL.md
```

### 실행 경로
- **Aside MCP 연결 시**: `SKILL.md`의 "선택 A" 절차대로 `render-js` → Aside MCP `repl` → `ingest` 실행 후 `filter_prompt.md` 기준으로 브리핑 생성
- **Bash(CLI) 사용 시**:
  ```bash
  python job_collector.py collect --agent claude
  ```

## 2. Claude 웹/데스크톱 (터미널·MCP 없이 쓰는 경우)
1. 터미널에서 수집을 먼저 실행합니다:
   ```bash
   python job_collector.py collect --agent claude
   ```
2. `filter_prompt.md` 내용을 프로젝트 지침(Custom Instructions / Project Knowledge)에 넣고, `state/latest_collect.json`(또는 `output/YYYY-MM-DD_채용브리핑.md`)을 대화에 첨부하면 프로필 기준에 맞춰 표로 정리해 줍니다.
