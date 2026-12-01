"""행동 완료 7일 뒤 재확인 결과 문구 (2026-12-02).

재확인(행동 키워드 질문 1개, 작은 표본)과 행동 전 값(정기 스캔: 요일별 키워드를 여러 표현으로, 큰 표본)은 조건이 다르다.
그래서 "노출되기 시작했다·유지되고 있다·사라졌다" 같은 **변화를 말하지 않고** 이번에 확인한 결과만 적는다.
"""


def rescan_summary(query: str, sample_size: int, mentioned_count: int) -> str:
    head = f"'{query} 추천' 질문을 제미나이에 {sample_size}회 물은 표본에서 "
    found = f"내 가게가 {mentioned_count}회 나왔습니다." if mentioned_count > 0 else "내 가게가 나타나지 않았습니다."
    return head + found + " 행동 전 측정과는 질문과 횟수가 달라 변화로 비교하지 않습니다."
