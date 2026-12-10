/**
 * 가이드의 "한 달 후 목표"(next_month_goal)는 생성 시점의 연월("2026년 11월 기준으로 한 달 후…")이 문장 안에 박혀 저장된다
 * (backend guide_generator.py 프롬프트가 강제). 그대로 두면 한 달이 지난 뒤에도 "이번 달 목표"로 낡은 날짜가 보인다.
 * 생성한 지 이 일수를 넘기면 대시보드의 "이번 달 목표"로 보여 주지 않는다(제안값 — 문장이 "한 달 후"를 말하므로 한 달로 잡았다).
 */
export const GUIDE_GOAL_MAX_AGE_DAYS = 30;

export function freshGuideGoal(
  goal: string | null | undefined,
  generatedAt: string | null | undefined,
  now: number = Date.now(),
): string | null {
  if (!goal) return null;
  // 생성 시각을 알 수 없으면 판단하지 않고 기존처럼 보여 준다(없는 근거로 숨기지 않는다).
  if (!generatedAt) return goal;
  const t = Date.parse(generatedAt);
  if (Number.isNaN(t)) return goal;
  const ageDays = (now - t) / 86_400_000;
  return ageDays > GUIDE_GOAL_MAX_AGE_DAYS ? null : goal;
}
