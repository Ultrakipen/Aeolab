import { Card, kst, num, type Numbers, type Summary } from "./shared";

const ROWS: { key: keyof Numbers; label: string }[] = [
  { key: "visitors", label: "방문자" },
  { key: "member_visitors", label: "로그인 방문자" },
  { key: "sessions", label: "방문 횟수" },
  { key: "pageviews", label: "본 화면 수" },
  { key: "trial_start", label: "체험 시작(명)" },
  { key: "trial_complete", label: "체험 결과(명)" },
  { key: "signup_complete", label: "가입 신청(명)" },
  { key: "subscription_active", label: "결제 완료 화면(명)" },
];

export function Comparison({ data }: { data: Summary }) {
  const { current, previous, note, previous_from, previous_to } = data.comparison;
  return (
    <Card title="이전 기간과 비교"
      note={previous ? `이전 기간: ${kst(previous_from)} ~ ${kst(previous_to)} · 방문이 적으면 작은 차이도 크게 보이므로 건수로 보여줍니다.` : undefined}>
      {!previous ? <p className="text-sm text-gray-600">{note}</p> : (
        <ul className="grid gap-x-6 md:grid-cols-2">
          {ROWS.map((r) => {
            const diff = current[r.key] - previous[r.key];
            return (
              <li key={r.key} className="flex items-baseline justify-between gap-3 border-b border-gray-100 py-2 text-sm">
                <span className="text-gray-700">{r.label}</span>
                <span className="text-right text-gray-900">
                  <b>{num(current[r.key])}</b>
                  <span className="text-gray-600"> · 이전 {num(previous[r.key])} ({diff > 0 ? `+${num(diff)}` : num(diff)})</span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
