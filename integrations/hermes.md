# Hermes 연동 가이드

## 1. 스킬 연결
이 저장소의 `skills/aside-job-scraper/SKILL.md`를 Hermes 스킬 폴더에 복사(또는 심볼릭 링크)합니다.

- 경로 예시: `<hermes_skills_dir>/aside-job-scraper/SKILL.md`
- 기존에 개인용 설정 파일이 다른 폴더에 있다면 덮어쓰지 말고, 해당 개인 폴더를 `ASIDE_JOB_SCRAPER_HOME` 환경변수로 지정하거나 새 폴더에서 별도로 `setup`을 실행하세요.

## 2. 환경변수 (선택)
```bash
export ASIDE_JOB_SCRAPER_HOME="/path/to/my-private-job-config"   # 개인 설정 폴더 분리 시
export ASIDE_CLI="/path/to/aside"                                 # PATH에 없을 때
export ASIDE_ACCOUNT="your-account"                               # 기본 계정이 아닐 때
export OPENAI_API_KEY="sk-..."                                    # summarize용 (선택)
```

## 3. 실행 명령
Hermes는 Aside CLI를 직접 호출해 수집하고, 현재 선택된 Hermes 모델로 브리핑을 정리합니다.
```bash
python "<repo_dir>/job_collector.py" check
python "<repo_dir>/job_collector.py" collect --agent hermes
```

수집이 끝나면 Hermes가 `filter_prompt.md`, `calendar_jobs.json`, `state/latest_collect.json`을 읽고 `output/YYYY-MM-DD_채용브리핑.md`를 생성합니다.

> NVIDIA NIM API 등을 `summarize`에서 직접 호출하고 싶다면 `sites.json`의 `settings`에서 `llm_provider`를 `"nvidia_nim"`, `llm_api_key_env`를 `"NVIDIA_API_KEY"`로 설정하면 됩니다.
