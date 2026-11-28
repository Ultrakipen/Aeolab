# 자체 방문 통계 (`/admin/visitors`) — 2026-11-28 배포, 11-29 확장

## 구성
- 수집: `frontend/components/analytics/VisitTracker.tsx` + `frontend/lib/visit.ts` → `POST /api/visit` (`backend/routers/visits.py`)
- 행동: 기존 `trackEvent`(`frontend/lib/analytics.ts`)가 허용 목록에 있는 것만 `sendVisitAction`으로 함께 보낸다
- 저장·집계·백업: `backend/services/visit_store.py` — 서버 SQLite `backend/data/visits/visits.db` (Supabase 미사용)
- 조회: `GET /admin/visitors/summary?days&audience&device&limit` → `frontend/app/admin/visitors/`
- 백업: 스케줄러 `visit_stats_backup` 매일 05:40 KST → `backend/data/visits/backups/`, 7일 보관
- 시험: `backend/tests/test_visit_stats.py`, `test_visit_stats_extras.py`, `test_visit_stats_frontend_sync.py`(프런트를 먼저 배포)
- 서버 폴더 권한: `data/visits` 700 (11-29 서버에서 직접 설정 — 서버를 새로 만들면 다시 설정)

## 화면
수집 상태 요약, 방문자 지표, 방문→체험→가입→결제(유입 경로별), 이전 기간 비교, 날짜·시간대, 유입 경로·캠페인, 홍보 링크 만들기,
한 일, 화면별 조회·본 시간, 기기·브라우저·OS, 처음·마지막 화면, 최근 방문(화면+행동), CSV, 수집 상태·이 브라우저 제외/포함

## 원칙
- IP·전체 User-Agent·이메일·회원 id·검색어·입력 내용·점수를 저장하지 않는다.
- **행동을 추가하려면** `visit_store.ACTIONS`와 `lib/visit.ts VISIT_ACTIONS`를 함께 고치고(대조 시험이 강제), 개인정보처리방침 2항을 확인한다.
- 배포 순서: 수집 요청 형식을 바꾸면 **백엔드 먼저**. 11-28판 백엔드는 모르는 종류의 요청을 화면 조회로 저장했다(11-29부터는 거절).
- 보관 90일. 복사본에는 83일이 넘은 기록을 넣지 않아 어떤 기록도 90일을 넘겨 남지 않는다(`VISIT_RETENTION_DAYS`를 바꾸면 방침도).
- 하루 상한: 화면 20,000건, 행동·시간 각 40,000건. IP당 분당 120건(행동·시간 포함).
- 끄기: 서버 `backend/.env`에 `VISIT_TRACKING_ENABLED=false` 후 재시작.
- 시행: 방문 통계 11-28, 행동·본 시간 11-29. 사용자 확인 "사이트에 가입자가 없음, 관리자만 확인"(11-28)에 따라 7일 유예 없이 시행.
  실제 이용자가 생긴 뒤 방침을 바꿀 때는 7일 사전 공지.

## 숫자의 뜻
- 단계별 수치는 각 단계를 따로 센 방문자 수다(순서를 강제하지 않음). 유입 경로는 방문자의 '이 기간 첫 방문' 기준.
- 가입 신청 = 인증 메일 발송. 확정 가입·결제는 `/admin/growth-funnel`.
- 본 시간 = 화면이 보이던 시간의 방문별 합의 중간값. 측정 5회 미만은 참고용.
- 의심 접속(1분 15화면 이상·한 방문 100화면 이상)은 잠정 기준. 표시만 하고 제외하지 않는다.
- 이전 기간 비교는 이전 기간 시작 전부터 기록이 있을 때만(오늘은 어제 같은 시각까지와).

## 11-29에 고친 결함
- 전화번호 판정이 날짜(`2026-11-28`)까지 잡아 캠페인 이름을 버리고 주소를 `:id`로 바꿨다.
- 체험 시작 계측(`trackTrialStart`)을 부르는 곳이 없었다(GA4에도 11-29 전에는 보내지 않음).

## 접속 국가
`aeolab.co.kr`의 DNS는 Cloudflare에서 관리하지만 서버 IP로 직접 연결된다(응답에 `cf-ray` 없음, 11-29 확인). 따라서 `CF-IPCountry`가 없다.
Cloudflare 프록시를 켜는 것은 접속 경로를 바꾸는 일이라 하지 않았다(과거 지연 원인 중 하나가 해외 우회 — `docs/dashboard_load_delay_investigation_v1.0.md`). 국가 카드는 값이 있을 때만 보인다.

## 한계·미확인
- 방문자는 브라우저 기준 추정. 행동 값은 브라우저가 보낸 것이라 누락·조작 가능.
- 백업은 같은 서버에만 있다(서버를 잃으면 함께 사라짐).
- 미확인: 실제 관리자 계정으로 연 화면, 로그인 상태의 실사이트 기록, 서버 `ADMIN_EMAILS` 설정 여부(화면의 수집 상태에 표시),
  05:40 예약 백업의 첫 자동 실행(11-29 수동 실행은 확인), 실사이트의 체험·가입·결제 행동(체험 시작은 로컬 빌드에서 측정 요청을 막고 확인).
- 로컬 개발 서버(`next dev`)에서는 화면 조회 전송이 일부 빠졌다. 로컬 빌드와 실사이트에서는 정상(원인 미확정).
