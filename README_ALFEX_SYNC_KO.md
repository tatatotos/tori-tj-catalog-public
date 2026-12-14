# TORI × 번호책 (Alfex4936) 카탈로그 연동

운영자가 사용 허락을 확인한 원본: https://github.com/Alfex4936/tj-media-karaoke-api
`gh-pages`의 일반 공개 브라우저 카탈로그를 데이터 형식에 맞춰 읽는다. 원본 코드/UI를 실행하거나 복제하지 않는다.
GitHub Actions (ubuntu-latest), 매일 06:30 KST 및 수동 실행. 기존 PC 불필요.

- TJ 번호 정규화 후 중복 제거. 같은 번호의 TORI 제목, 가수 및 기존 후보/검증 영상 ID는 그대로 보존하며, 원본과 불일치하면 보고서에만 기록.
- 장르 정보가 없는 신규 곡은 기타(ETC)로 별도 분류. MR/MV 여부는 유튜브 ID가 아님.
- 원본의 날짜/작사/작곡/별칭 등은 `v2/upstream-meta/`에 보존. 기존 8열 포맷은 변경하지 않음.
- 기존 페이지 번호와 기존 곡 위치를 유지하면서 필요한 추가 페이지를 생성. 새 URL은 VRChat에서 별도의 에디터 VRCUrl 갱신이 필요할 수 있음.
- `v2/alfex-sync-status.json`은 마지막 추가 병합의 전후 숫자/원본 커밋을 기록. 실시간 링크 상태는 `status.json` 및 `v2/auto-update-status.json`.
- 신곡 날짜는 원본 제공 범위 내에서만 사용. 원본에는 실제 인기 순위와 직접 반주 YouTube ID가 없으므로 기존 일일 공식 TJ/KY 신곡/인기 수집과 미매칭 영상 검색은 계속 유지한다. 기타 곡은 공식 TJ 번호/제목/가수 설명 일치 검증(pass 3)으로만 검색.
- 최초 백업: https://github.com/tatatotos/tori-tj-catalog-public/tree/backup/pre-alfex-sync-20261214

원본 포맷이 바뀌면 추측해서 데이터를 공개하지 않고 동기화 작업이 실패하도록 설계했다. GitHub push가 경쟁 변경으로 거절되면 기존 공개 데이터는 유지하고 다음 실행에서 다시 동기화한다.
