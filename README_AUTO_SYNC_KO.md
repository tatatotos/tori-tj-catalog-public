# TORI TJ — PC 없이 자동 갱신

- 실행: GitHub Actions 매일 **한국 시간 오전 6시**, 또는 Actions의 **Run workflow** 버튼. GitHub 예약 실행은 지연될 수 있음.
- 월드 검색: 기존 `v2/number`, `v2/title`, `v2/artist` JSON 주소는 유지하며, 기존 72,791곡을 삭제하거나 덮어쓰지 않음.
- 매일 공식 TJ 유튜브 채널 **공개 RSS**를 최대 1회 조회. 영상 제목/가수가 공개 카탈로그 곡과 **유일하게 정확히 일치하고 기존 영상 ID가 빈 경우**만 영상 ID 후보를 보충. 기존 주소가 있으면 무조건 보존.
- **신곡 번호·제목·가수 수집:** TJ 공식 홈페이지에는 임의 수집/복제/연동 금지 고지가 있어 자동 크롤링하지 않음. 소유·이용 권한이 확인된 신곡 입력을 `incoming/approved_songs.json`에 추가하면 예약된 Actions가 해당 변경을 서버 카탈로그에 배포함. 현재 이 파일은 빈 목록이며, 새로운 곡 번호를 임의로 만들지 않음.
- 승인 자료 형식 예: `{"schema":1,"songs":[{"number":"123456","title":"곡명","artist":"가수명","category":"가요","videoId":""}]}`. 카테고리: 가요/팝송/일본곡. videoId는 확인된 YouTube 11자리 ID 또는 빈 문자열.
- 새 곡을 넣으려는 검색 주소가 현재 업로드된 월드에 없거나 서버 페이지 500곡/96KiB 제한을 넘으면 그 곡은 **배포 보류**하고 `v2/auto-update-status.json`에 이유를 기록. 누락된 주소를 임의로 만들지 않음.
- 데이터 업데이트가 이뤄져도 **VRChat Udon은 런타임에 새 `VRCUrl`을 생성할 수 없음**. 기존 월드에 Editor-baked URL이 없는 신규 영상은 검색 결과에 나오더라도 자동 예약·재생되지 않음. 재생 가능한 신곡 링크의 자동 반영에는 별도 월드 빌드/업로드 또는 공식 지원되는 영상 URL 재생 방식 변경이 필요함.
- 월드 접속 시에는 PC의 파일을 읽지 않음. 공개 GitHub Pages의 HTTPS JSON을 검색할 때 다운로드. URL 수정은 `v2/...` JSON 및 GitHub Pages 배포 완료 이후 반영됨.
- 주요 파일: `tools/tori_catalog_autosync.py`, `.github/workflows/tori-tj-daily.yml`, `v2/auto-update-status.json`.
- 216,346개 이전 서버의 원본 데이터는 공개 GitHub 저장소에 업로드하지 않음. 다만 이미 곡번호·제목·가수가 대조된 **17,901개의 YouTube 영상 ID**만 공개 가능한 미검증 후보로 분리하여 `incoming/approved_video_links.json`에 보관함. 기존 서버에 영상 ID가 있는 곡은 보존하고, 빈 곡번호에만 후보를 채움. 실제 VRChat/YAMA 재생은 별도 테스트가 필요함.
- 서버 현황과 신규 영상 ID 개수는 `v2/auto-update-status.json`과 `status.json`을 확인. GitHub Pages 자체가 정상 배포되어야 월드에서 JSON 업데이트를 받을 수 있음.
