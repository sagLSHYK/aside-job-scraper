# 기여 및 피드백 안내 (CONTRIBUTING)

`aside-job-scraper`에 관심을 가져주셔서 감사합니다.
개인 이메일은 외부에 공개하지 않으며, 모든 피드백과 수정 제안은 **GitHub 저장소**에서 받습니다.

## 1. 피드백 및 버그 제보
- **버그 제보**: [Issues](../../issues/new?template=bug_report.md)에 환경(OS, Python 버전, 사용 에이전트)과 재현 방법을 남겨 주세요.
- **기능 제안·개선 피드백**: [Issues](../../issues/new?template=feature_request.md)에 원하는 기능과 사용 시나리오를 남겨 주세요.
- **보안 취약점 제보**: 공개 이슈 대신 저장소의 **GitHub Security Advisories**(비공개 제보)를 이용해 주세요.

> **주의**: 이슈나 PR을 올릴 때 본인 개인정보, 실제 `sites.json`/`profile.json`/`calendar_jobs.json`, API 키, 토큰, 웹훅, `.ics` 주소 등이 포함되지 않도록 꼭 제거해 주세요.

## 2. 코드 수정 제안 (Pull Request)
1. 이 저장소를 Fork하고 새 브랜치를 만듭니다.
2. 변경 사항을 구현한 뒤 아래 검증을 실행합니다:
   ```bash
   python -m py_compile job_collector.py
   python -m unittest discover -s tests -v
   ```
3. Pull Request를 열어 변경 목적과 테스트 결과를 적어 주세요. 검토 및 승인 후 반영됩니다.

## 3. PR에 포함하지 말아야 할 것
- **개인 설정/수집 데이터**: `sites.json`, `profile.json`, `filter_prompt.md`, `calendar_jobs.json`, `state/`, `output/`, `.env`
- **특정 실제 사이트 크롤러 프리셋**: 면책 및 범용성 유지를 위해 `sites.example.json`은 빈 배열(`[]`)을 유지합니다.
- **차단 우회 코드**: UA 스푸핑, 프록시, CAPTCHA/보안 확인 우회 기능은 받지 않습니다.
- **비밀 정보**: API 키, 토큰, 웹훅 URL, 개인 이메일

## 4. 라이선스
기여하신 코드는 본 저장소와 동일한 **GNU AGPL-3.0** 라이선스로 배포되는 것에 동의한 것으로 간주됩니다. ([LICENSE](LICENSE) 참고)
