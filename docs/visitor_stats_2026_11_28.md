# 자체 방문 통계 (`/admin/visitors`) — 2026-11-28

## 구성
- 수집: `frontend/components/analytics/VisitTracker.tsx` + `frontend/lib/visit.ts` → `POST /api/visit` (`backend/routers/visits.py`)
- 저장·집계: `backend/services/visit_store.py` — 서버 SQLite `backend/data/visits/visits.db` (Supabase 미사용, SQL 실행 불필요)
- 조회: `GET /admin/visitors/summary` (관리자 키) → 화면 `frontend/app/admin/visitors/`
- 시험: `backend/tests/test_visit_stats.py`

## 원칙
- IP·전체 User-Agent·이메일·회원 id·검색어를 저장하지 않는다. 항목을 늘리면 개인정보처리방침(2·3·9항)을 먼저 고친다.
- 보관 90일(`VISIT_RETENTION_DAYS` — 바꾸면 방침도). 하루 저장 상한 20,000건(`VISIT_MAX_ROWS_PER_DAY`), IP당 분당 120건.
- 끄기: 서버 `backend/.env`에 `VISIT_TRACKING_ENABLED=false` 후 백엔드 재시작.
- 제외: 알려진 봇, 관리자 화면을 연 브라우저(기존 기록도 삭제), `ADMIN_EMAILS`·`VISIT_EXCLUDE_EMAILS` 계정(백엔드 환경변수에 있을 때).
- 시행일: 2026-11-28. 사용자 확인 "사이트에 가입자가 없음, 관리자만 확인"에 따라 7일 유예 없이 시행. 실제 이용자가 생긴 뒤 방침을 바꿀 때는 7일 사전 공지.

## 유입 표시 링크
`https://aeolab.co.kr/?utm_source=iboss&utm_campaign=post1`

## 한계·미확인
- 방문자는 브라우저 기준 추정. 체험·가입·결제는 '화면 도달'만(완료 수는 성장 퍼널).
- 방문 기록 파일은 백업 대상에 넣지 않았다(서버를 잃으면 사라진다).
- 미확인: 로그인 상태 실사이트 기록, 관리자 계정으로 연 실제 `/admin/visitors` 화면, 백엔드의 `ADMIN_EMAILS` 설정 여부.
- 국가: 11-28 시험 방문에서 값이 들어오지 않았다(`CF-IPCountry` 헤더). 원인 미확인.
