import { Card, Empty, num, type Summary } from "./shared";

const STEPS = [
  { key: "visitors", label: "방문자" },
  { key: "reach_trial", label: "체험 화면" },
  { key: "trial_start", label: "체험 시작" },
  { key: "trial_complete", label: "체험 결과" },
  { key: "reach_signup", label: "가입 화면" },
  { key: "signup_complete", label: "가입 신청" },
  { key: "subscription_active", label: "결제 완료 화면" },
];

export function Funnel({ data }: { data: Summary }) {
  const { total, by_source } = data.funnel;
  return (
    <Card title="방문 → 체험 → 가입 → 결제" note="각 단계를 한 방문자 수(명)입니다. 단계마다 따로 세므로 뒤 단계가 앞 단계보다 많을 수 있습니다.">
      {!total.visitors ? <Empty /> : (
        <>
          <ol className="grid grid-cols-2 gap-2 md:grid-cols-7">
            {STEPS.map((s) => (
              <li key={s.key} className="rounded-lg bg-gray-50 p-3">
                <div className="text-sm text-gray-600">{s.label}</div>
                <div className="text-xl font-bold text-gray-900">{num(total[s.key] ?? 0)}</div>
              </li>
            ))}
          </ol>
          <h3 className="mb-2 mt-5 text-sm font-bold text-gray-900">유입 경로별 (방문자가 이 기간에 처음 들어온 경로 기준)</h3>
          <div className="hidden overflow-x-auto md:block" tabIndex={0}>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-left text-gray-600">
                  <th className="py-2 pr-3 font-medium">유입 경로</th>
                  {STEPS.map((s) => <th key={s.key} className="px-2 py-2 text-right font-medium">{s.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {by_source.map((r) => (
                  <tr key={r.name} className="border-b border-gray-100">
                    <td className="break-all py-2 pr-3 text-gray-900">{r.name}</td>
                    {STEPS.map((s) => <td key={s.key} className="px-2 py-2 text-right">{num(r[s.key] ?? 0)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="space-y-2 md:hidden">
            {by_source.map((r) => (
              <li key={r.name} className="rounded-lg border border-gray-100 p-3 text-sm">
                <div className="break-all font-semibold text-gray-900">{r.name}</div>
                <div className="mt-1 grid grid-cols-2 gap-x-3 text-gray-700">
                  {STEPS.map((s) => <span key={s.key}>{s.label} {num(r[s.key] ?? 0)}명</span>)}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="mt-3 text-sm text-gray-600">
        &lsquo;가입 신청&rsquo;은 인증 메일을 보낸 시점이라 가입 확정이 아닙니다. 결제·가입의 확정 수치는 성장 퍼널 화면(저장된 계정·구독 자료)을 기준으로 하세요.
        인증 메일을 다른 기기에서 열면 다른 방문자로 셉니다.
      </p>
    </Card>
  );
}
