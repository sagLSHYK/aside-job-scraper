# ChatGPT / OpenAI Codex CLI 연동 가이드

## 1. Codex CLI에서 사용
Codex CLI는 저장소 루트의 `AGENTS.md`를 자동으로 읽습니다.

```bash
cd aside-job-scraper
python job_collector.py setup
codex "오늘 채용공고를 수집하고 filter_prompt.md 기준으로 브리핑해줘"
```

CLI 실행 명령:
```bash
python job_collector.py collect --agent codex
```

환경에 `OPENAI_API_KEY`가 설정되어 있다면 한 줄로 수집과 LLM 요약까지 끝낼 수 있습니다:
```bash
python job_collector.py run --agent codex
```

## 2. ChatGPT 웹 / Custom GPT에서 사용 (CLI 직접 실행 불가 환경)
1. 내 PC 터미널에서 아래 명령으로 수집 결과를 만듭니다:
   ```bash
   python job_collector.py collect --agent chatgpt
   ```
2. `filter_prompt.md`의 내용을 ChatGPT Custom Instructions(또는 Custom GPT 지침)에 붙여넣습니다.
3. 생성된 `state/latest_collect.json` 파일(및 있다면 `calendar_jobs.json`)을 대화에 업로드해 필터링을 요청합니다.
   - 필요하면 `sites.json`에서 `llm_provider`를 `"none"`으로 두고 수집 전용으로만 써도 됩니다.
