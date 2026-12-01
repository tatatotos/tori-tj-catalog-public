# TORI TJ — PC 없이 자동 갱신

## 미확보 영상 ID 자동 수집 (2026-12-01 개편)

- **실제 미확보곡 검색기**: `tools/tori_missing_video_scout.py`. 서버 카탈로그에서 영상 ID가 빈 곡만 추출하며, 이전 검색 실패 곡도 순환 재검색한다. 중복 TJ 번호는 한 곡으로 간주한다.
- **예약 실행 폐지 (2026-12-01)**: GitHub Actions의 수동 시작 1회로 `tools/tori_continuous_sweep.py`가 남은 곡 전체를 **중복 없이 한 번씩** 검사한다. 회당 최대 120곡을 검색하고 매 묶음의 진행 상황·신규 영상 후보를 공개 GitHub에 즉시 체크포인트 저장한다. 한 GitHub 실행의 자원 제한에 도달하면 오류가 없는 한 다음 실행을 자동으로 연결한다. 유튜브가 차단·속도 제한을 걸면 중단하며 반복해서 무리하게 요청하지 않는다. 실시간으로 검증 가능한 후보가 없는 곡은 그대로 미확보로 남는다.
- **전체 순회**: 일본곡 50%, 팝송 30%, 가요 20% 비율로 검사하되, 남은 카테고리가 적으면 다른 곡으로 검사량을 재배분한다. 검사한 곡번호 전체와 오류 재검색 대기열을 `incoming/missing_search_state.json`에 기록하여 같은 미확보곡을 반복 검색하지 않고 이어간다. 전체 11,302곡을 한 번씩 확인하면 순회를 종료한다.
- **정확성 조건**: 곡명·가수·허용된 노래방 채널 ID가 모두 일치한 유일한 영상만 미검증 후보로 추가한다. Remix/Disco/Live 등 특별 버전은 같은 버전인 경우에만 연결한다. 애매하거나 검색 실패한 곡은 자동 등록하지 않는다.
- **검색 방식**: `TORI_YOUTUBE_API_KEY` GitHub Actions Secret이 있으면 공식 YouTube Data API를 사용한다. 없으면 yt-dlp 공개 검색을 소량 시도하며 YouTube 변경, 차단 또는 속도 제한으로 실패할 수 있다.
- **검색 현황**: `v2/missing-search-status.json`에 최근 검색 건수·새로 찾은 후보·오류·큐 개수를 보고하고, `v2/auto-update-status.json`에 서버 반영 후 전체 영상 ID 후보 개수를 표시한다. 일치 후보는 기존 공개 검색 JSON에 자동 반영된다. `tools/tori_safe_publish.py`가 최신 GitHub 데이터를 다시 불러와 후보 ID를 병합하므로 병렬 실행 시 다른 커밋을 덮어쓰지 않는다.
- **범위**: YouTube에 공개된 반주 영상 ID만 연결한다. 실제 VRChat/YAMA 재생 가능성은 검증되지 않았으며 월드에 미리 등록되지 않은 `VRCUrl`은 재업로드 등 별도 조치가 필요하다. TJ 신곡번호 자체의 승인된 데이터 소스 수집은 별도 기능이다.

- **시작**: GitHub Actions > TORI TJ complete remaining video sweep > Run workflow. 예약 실행 없이 요청 시 연속 검색을 시작하고, 미검사 곡이 있는 정상 상태에서는 이어서 실행함. 카탈로그 영상 ID는 후보이며 재생 보장 아님.
- 월드 검색: 기존 `v2/number`, `v2/title`, `v2/artist` JSON 주소는 유지하며, 기존 72,791곡을 삭제하거나 덮어쓰지 않음.
- 매일 공식 TJ 유튜브 채널 **공개 RSS**를 최대 1회 조회. 영상 제목/가수가 공개 카탈로그 곡과 **유일하게 정확히 일치하고 기존 영상 ID가 빈 경우**만 영상 ID 후보를 보충. 기존 주소가 있으면 무조건 보존.
- **신곡 번호·제목·가수 수집:** TJ 공식 홈페이지에는 임의 수집/복제/연동 금지 고지가 있어 자동 크롤링하지 않음. 소유·이용 권한이 확인된 신곡 입력을 `incoming/approved_songs.json`에 추가하면 예약된 Actions가 해당 변경을 서버 카탈로그에 배포함. 현재 이 파일은 빈 목록이며, 새로운 곡 번호를 임의로 만들지 않음.
- 승인 자료 형식 예: `{"schema":1,"songs":[{"number":"123456","title":"곡명","artist":"가수명","category":"가요","videoId":""}]}`. 카테고리: 가요/팝송/일본곡. videoId는 확인된 YouTube 11자리 ID 또는 빈 문자열.
- 새 곡을 넣으려는 검색 주소가 현재 업로드된 월드에 없거나 서버 페이지 500곡/96KiB 제한을 넘으면 그 곡은 **배포 보류**하고 `v2/auto-update-status.json`에 이유를 기록. 누락된 주소를 임의로 만들지 않음.
- 데이터 업데이트가 이뤄져도 **VRChat Udon은 런타임에 새 `VRCUrl`을 생성할 수 없음**. 기존 월드에 Editor-baked URL이 없는 신규 영상은 검색 결과에 나오더라도 자동 예약·재생되지 않음. 재생 가능한 신곡 링크의 자동 반영에는 별도 월드 빌드/업로드 또는 공식 지원되는 영상 URL 재생 방식 변경이 필요함.
- 월드 접속 시에는 PC의 파일을 읽지 않음. 공개 GitHub Pages의 HTTPS JSON을 검색할 때 다운로드. URL 수정은 `v2/...` JSON 및 GitHub Pages 배포 완료 이후 반영됨.
- 주요 파일: `tools/tori_catalog_autosync.py`, `.github/workflows/tori-tj-daily.yml`, `v2/auto-update-status.json`.
- 이전 서버의 원본 데이터는 공개 GitHub 저장소에 업로드하지 않음. 곡번호·제목·가수와 대조한 공개 YouTube 영상 ID 후보만 `incoming/approved_video_links.json`에 보관함. 후보 개수는 누적 변경되며 기존 링크는 보존하고 빈 곡번호에만 채움. 실제 VRChat/YAMA 재생은 별도 테스트가 필요함.
- 서버 현황과 신규 영상 ID 개수는 `v2/auto-update-status.json`과 `status.json`을 확인. GitHub Pages 자체가 정상 배포되어야 월드에서 JSON 업데이트를 받을 수 있음.
