"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";

const ADMIN_PROXY = "/api/admin-proxy";

interface Count { name: string; count: number }
interface Session {
  start: number; end: number; logged_in: boolean; source: string; ref_host: string | null;
  utm_medium: string | null; utm_campaign: string | null; device: string; browser: string; os: string;
  country: string | null; visitor: string; is_returning: boolean; page_count: number;
  pages: { ts: number; path: string; logged_in: boolean }[];
}
interface Summary {
  enabled: boolean; truncated: boolean; collecting_since: number | null; generated_at: number; retention_days: number;
  totals: {
    visitors: number; member_visitors: number; guest_visitors: number; new_visitors: number; returning_visitors: number;
    sessions: number; member_sessions: number; pageviews: number; single_page_sessions: number; active_now: number;
  };
  daily: { date: string; member: number; guest: number; sessions: number; pageviews: number }[];
  hourly: { hour: number; sessions: number }[];
  sources: { name: string; sessions: number; visitors: number; reach: Record<string, number> }[];
  reach_steps: { key: string; label: string }[];
  pages: { name: string; count: number; visitors: number }[];
  devices: Count[]; browsers: Count[]; os: Count[]; countries: Count[];
  entry_pages: Count[]; exit_pages: Count[]; campaigns: Count[];
  recent: Session[];
}

const PERIODS = [
  { value: 1, label: "오늘" }, { value: 7, label: "7일" }, { value: 30, label: "30일" }, { value: 90, label: "90일" },
];
const AUDIENCES = [
  { value: "all", label: "전체" }, { value: "guest", label: "비로그인" }, { value: "member", label: "로그인" },
];
const DEVICES = [
  { value: "all", label: "모든 기기" }, { value: "PC", label: "PC" },
  { value: "모바일", label: "모바일" }, { value: "태블릿", label: "태블릿" },
];

const kst = (ts: number, withDate = true) =>
  new Date(ts * 1000).toLocaleString("ko-KR", {
    timeZone: "Asia/Seoul", hour12: false, hour: "2-digit", minute: "2-digit",
    ...(withDate ? { month: "numeric", day: "numeric" } : {}),
  });
const num = (n: number) => n.toLocaleString("ko-KR");

function Segment<T extends string | number>({ label, options, value, onChange }: {
  label: string; options: { value: T; label: string }[]; value: T; onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex rounded-lg border border-gray-200 bg-white p-0.5">
      {options.map((o) => (
        <button
          key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}
          className={`flex-1 md:flex-none whitespace-nowrap rounded-md px-3 py-2 text-sm ${
            value === o.value ? "bg-blue-600 font-semibold text-white" : "text-gray-700 hover:bg-gray-100"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Card({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="min-w-0 rounded-xl border border-gray-200 bg-white p-4 md:p-5">
      <h2 className="text-base font-bold text-gray-900">{title}</h2>
      {note && <p className="mt-0.5 text-sm text-gray-600">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

function Stat({ label, value, sub }: { label: string; value: number; sub?: string }) {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-3 md:p-4">
      <div className="text-sm text-gray-600">{label}</div>
      <div className="text-2xl font-bold text-gray-900">{num(value)}</div>
      {sub && <div className="text-sm text-gray-600">{sub}</div>}
    </div>
  );
}

function BarList({ rows, unit = "회" }: { rows: Count[]; unit?: string }) {
  if (!rows.length) return <p className="text-sm text-gray-600">해당 기록 없음</p>;
  const max = Math.max(...rows.map((r) => r.count), 1);
  const total = rows.reduce((a, r) => a + r.count, 0);
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.name}>
          <div className="flex justify-between gap-3 text-sm">
            <span className="min-w-0 break-all text-gray-800">{r.name}</span>
            <span className="shrink-0 text-gray-600">{num(r.count)}{unit} · {Math.round((r.count / total) * 100)}%</span>
          </div>
          <div className="mt-1 h-1.5 rounded bg-gray-100">
            <div className="h-1.5 rounded bg-blue-500" style={{ width: `${(r.count / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function DailyChart({ rows }: { rows: Summary["daily"] }) {
  const max = Math.max(...rows.map((r) => r.member + r.guest), 1);
  return (
    <>
      <div className="mb-2 flex gap-4 text-sm text-gray-700">
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-gray-400" />비로그인</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm bg-blue-600" />로그인</span>
      </div>
      {/* PC: 세로 막대 */}
      <div className="hidden h-40 items-end gap-px md:flex">
        {rows.map((r) => (
          <div key={r.date} className="flex h-full min-w-0 flex-1 flex-col justify-end"
            title={`${r.date} · 비로그인 ${r.guest}명 · 로그인 ${r.member}명 · 방문 ${r.sessions}회`}>
            <div className="rounded-t-sm bg-blue-600" style={{ height: `${(r.member / max) * 100}%` }} />
            <div className="bg-gray-400" style={{ height: `${(r.guest / max) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="hidden justify-between text-sm text-gray-600 md:flex">
        <span>{rows[0]?.date}</span><span>하루 최대 {num(max)}명</span><span>{rows[rows.length - 1]?.date}</span>
      </div>
      {/* 모바일: 날짜별 목록(최근 순) */}
      <ul className="max-h-80 space-y-1.5 overflow-y-auto md:hidden" tabIndex={0}>
        {[...rows].reverse().map((r) => (
          <li key={r.date} className="flex items-center gap-2 text-sm">
            <span className="w-12 shrink-0 text-gray-700">{r.date.slice(5)}</span>
            <span className="flex h-3 flex-1 overflow-hidden rounded bg-gray-100">
              <span className="bg-blue-600" style={{ width: `${(r.member / max) * 100}%` }} />
              <span className="bg-gray-400" style={{ width: `${(r.guest / max) * 100}%` }} />
            </span>
            <span className="w-24 shrink-0 text-right text-gray-600">비 {r.guest} · 로 {r.member}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function HourChart({ rows }: { rows: Summary["hourly"] }) {
  const max = Math.max(...rows.map((r) => r.sessions), 1);
  return (
    <>
      <div className="flex h-32 items-end gap-px">
        {rows.map((r) => (
          <div key={r.hour} className="flex h-full flex-1 flex-col justify-end" title={`${r.hour}시 · 방문 ${r.sessions}회`}>
            <div className="rounded-t-sm bg-blue-500" style={{ height: `${(r.sessions / max) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="flex justify-between text-sm text-gray-600">
        <span>0시</span><span>6시</span><span>12시</span><span>18시</span><span>23시</span>
      </div>
    </>
  );
}

function PagePath({ session }: { session: Session }) {
  return (
    <ol className="space-y-1 text-sm">
      {session.pages.map((p, i) => (
        <li key={`${p.ts}-${i}`} className="flex gap-2">
          <span className="shrink-0 text-gray-600">{kst(p.ts, false)}</span>
          <span className="break-all text-gray-800">{p.path}</span>
          {p.logged_in && <span className="shrink-0 text-blue-700">로그인</span>}
        </li>
      ))}
      {session.page_count > session.pages.length && (
        <li className="text-gray-600">이후 {session.page_count - session.pages.length}개 화면 생략</li>
      )}
    </ol>
  );
}

function RecentVisits({ rows }: { rows: Session[] }) {
  const [shown, setShown] = useState(20);
  if (!rows.length) return <p className="text-sm text-gray-600">해당 기록 없음</p>;
  return (
    <>
      <ul className="divide-y divide-gray-100">
        {rows.slice(0, shown).map((s) => {
          const key = `${s.visitor}-${s.start}`;
          const badge = (
            <span className={`rounded px-1.5 py-0.5 text-sm font-semibold ${s.logged_in ? "bg-blue-50 text-blue-700" : "bg-gray-100 text-gray-700"}`}>
              {s.logged_in ? "로그인" : "비로그인"}
            </span>
          );
          const where = `${s.source}${s.utm_campaign ? ` (${s.utm_campaign})` : ""}`;
          const client = `${s.device} · ${s.browser} · ${s.os}${s.country ? ` · ${s.country}` : ""}`;
          return (
            <li key={key}>
              <details>
                <summary className="cursor-pointer py-3">
                  {/* PC: 한 줄 */}
                  <span className="hidden grid-cols-[7rem_5.5rem_minmax(0,1fr)_minmax(0,1.3fr)_8rem] items-center gap-2 align-middle text-sm md:inline-grid md:w-[calc(100%-1.5rem)]">
                    <span className="text-gray-700">{kst(s.start)}</span>
                    <span>{badge}</span>
                    <span className="truncate text-gray-900">{where}</span>
                    <span className="truncate text-gray-600">{client}</span>
                    <span className="text-right text-gray-600">{s.page_count}화면 · {s.is_returning ? "재방문" : "신규"}</span>
                  </span>
                  {/* 모바일: 카드 */}
                  <span className="inline-block w-[calc(100%-1.5rem)] align-top text-sm md:hidden">
                    <span className="flex items-center justify-between gap-2"><span className="text-gray-700">{kst(s.start)}</span>{badge}</span>
                    <span className="mt-1 block break-all font-semibold text-gray-900">{where}</span>
                    <span className="block text-gray-600">{client}</span>
                    <span className="block text-gray-600">{s.page_count}화면 · {s.is_returning ? "재방문" : "신규"}</span>
                  </span>
                </summary>
                <div className="mb-3 rounded-lg bg-gray-50 p-3">
                  <p className="mb-2 text-sm text-gray-600">
                    익명 방문자 {s.visitor}
                    {s.ref_host ? ` · 이전 사이트 ${s.ref_host}` : ""}
                    {s.utm_medium ? ` · 매체 ${s.utm_medium}` : ""}
                  </p>
                  <PagePath session={s} />
                </div>
              </details>
            </li>
          );
        })}
      </ul>
      {rows.length > shown && (
        <button type="button" onClick={() => setShown((n) => n + 20)}
          className="mt-3 w-full rounded-lg border border-gray-200 py-2.5 text-sm text-gray-700 hover:bg-gray-50">
          더 보기
        </button>
      )}
    </>
  );
}

function Sources({ data }: { data: Summary }) {
  if (!data.sources.length) return <p className="text-sm text-gray-600">해당 기록 없음</p>;
  return (
    <>
      <div className="hidden overflow-x-auto md:block" tabIndex={0}>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200 text-left text-gray-600">
              <th className="py-2 pr-3 font-medium">유입 경로</th>
              <th className="px-2 py-2 text-right font-medium">방문</th>
              <th className="px-2 py-2 text-right font-medium">방문자</th>
              {data.reach_steps.map((s) => <th key={s.key} className="px-2 py-2 text-right font-medium">{s.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {data.sources.map((r) => (
              <tr key={r.name} className="border-b border-gray-100">
                <td className="break-all py-2 pr-3 text-gray-900">{r.name}</td>
                <td className="px-2 py-2 text-right">{num(r.sessions)}</td>
                <td className="px-2 py-2 text-right">{num(r.visitors)}</td>
                {data.reach_steps.map((s) => <td key={s.key} className="px-2 py-2 text-right">{num(r.reach[s.key] ?? 0)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="space-y-2 md:hidden">
        {data.sources.map((r) => (
          <li key={r.name} className="rounded-lg border border-gray-100 p-3 text-sm">
            <div className="break-all font-semibold text-gray-900">{r.name}</div>
            <div className="text-gray-700">방문 {num(r.sessions)}회 · 방문자 {num(r.visitors)}명</div>
            <div className="mt-1 grid grid-cols-2 gap-x-3 text-gray-600">
              {data.reach_steps.map((s) => <span key={s.key}>{s.label} {num(r.reach[s.key] ?? 0)}명</span>)}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

export default function AdminVisitorsClient() {
  const [days, setDays] = useState(7);
  const [audience, setAudience] = useState("all");
  const [device, setDevice] = useState("all");
  const [data, setData] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({ path: "admin/visitors/summary", days: String(days), audience, device });
      const res = await fetch(`${ADMIN_PROXY}?${qs}`, { signal, cache: "no-store" });
      if (!res.ok) throw new Error(String(res.status));
      setData(await res.json());
      setLoading(false);
    } catch {
      if (signal?.aborted) return;
      setData(null);
      setError("방문 기록을 불러오지 못했습니다.");
      setLoading(false);
    }
  }, [days, audience, device]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-gray-900 md:text-2xl">방문 통계</h1>
        <button type="button" onClick={() => void load()} disabled={loading}
          className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />새로고침
        </button>
      </div>

      <div className="flex flex-col gap-2 md:flex-row md:flex-wrap">
        <Segment label="기간" options={PERIODS} value={days} onChange={setDays} />
        <Segment label="로그인 여부" options={AUDIENCES} value={audience} onChange={setAudience} />
        <Segment label="기기" options={DEVICES} value={device} onChange={setDevice} />
      </div>

      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {loading && !data && (
        <div className="flex justify-center py-16"><Loader2 className="h-6 w-6 animate-spin text-gray-500" /></div>
      )}

      {data && (
        <div className={`space-y-4 ${loading ? "opacity-60" : ""}`}>
          {!data.enabled && (
            <p role="status" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              수집이 꺼져 있습니다 (VISIT_TRACKING_ENABLED=false). 새 방문은 기록되지 않습니다.
            </p>
          )}
          {data.truncated && (
            <p role="status" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              기록이 너무 많아 최근 것만 집계했습니다. 기간을 줄여 주세요.
            </p>
          )}
          <p className="text-sm text-gray-600">
            {data.collecting_since
              ? `보관 중인 가장 오래된 기록: ${kst(data.collecting_since)} (한국 시간) · ${data.retention_days}일 뒤 삭제`
              : "아직 데이터 없음 — 수집을 시작한 뒤 방문이 생기면 표시됩니다."}
          </p>

          <div className="grid grid-cols-2 gap-2 md:grid-cols-4 md:gap-3">
            <Stat label="방문자" value={data.totals.visitors}
              sub={`신규 ${num(data.totals.new_visitors)} · 재방문 ${num(data.totals.returning_visitors)}`} />
            <Stat label="비로그인 방문자" value={data.totals.guest_visitors} />
            <Stat label="로그인 방문자" value={data.totals.member_visitors} />
            <Stat label="최근 5분 방문자" value={data.totals.active_now} />
            <Stat label="방문 횟수" value={data.totals.sessions} sub={`로그인 ${num(data.totals.member_sessions)}회`} />
            <Stat label="본 화면 수" value={data.totals.pageviews}
              sub={data.totals.sessions ? `방문당 ${(data.totals.pageviews / data.totals.sessions).toFixed(1)}` : undefined} />
            <Stat label="한 화면만 보고 나감" value={data.totals.single_page_sessions}
              sub={data.totals.sessions ? `${Math.round((data.totals.single_page_sessions / data.totals.sessions) * 100)}%` : undefined} />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card title="날짜별 방문자"><DailyChart rows={data.daily} /></Card>
            <Card title="시간대별 방문" note="방문을 시작한 시각 (한국 시간)"><HourChart rows={data.hourly} /></Card>
          </div>

          <Card title="유입 경로" note="오른쪽 항목은 그 화면에 도달한 방문자 수입니다. 체험·가입·결제 완료 수가 아닙니다.">
            <Sources data={data} />
          </Card>

          <div className="grid gap-4 md:grid-cols-3">
            <Card title="PC·모바일"><BarList rows={data.devices} /></Card>
            <Card title="브라우저"><BarList rows={data.browsers} /></Card>
            <Card title="운영체제"><BarList rows={data.os} /></Card>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <Card title="처음 들어온 화면"><BarList rows={data.entry_pages} /></Card>
            <Card title="마지막으로 본 화면"><BarList rows={data.exit_pages} /></Card>
            <Card title="국가" note="Cloudflare가 알려준 경우만"><BarList rows={data.countries} /></Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card title="많이 본 화면">
              <BarList rows={data.pages.map((p) => ({ name: `${p.name} (${num(p.visitors)}명)`, count: p.count }))} />
            </Card>
            <Card title="링크 캠페인" note="utm_campaign 을 붙인 링크로 들어온 방문"><BarList rows={data.campaigns} /></Card>
          </div>

          <Card title="최근 방문" note="최근 100건. 누르면 본 화면을 순서대로 볼 수 있습니다.">
            <RecentVisits key={`${days}-${audience}-${device}`} rows={data.recent} />
          </Card>

          <div className="rounded-xl bg-gray-100 p-4 text-sm leading-relaxed text-gray-700">
            <p className="font-semibold text-gray-900">숫자를 읽을 때</p>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              <li>방문자 수는 브라우저 기준 추정치입니다. 같은 사람이 기기·브라우저를 바꾸면 따로 세고, 저장 정보를 지우면 신규로 셉니다.</li>
              <li>방문 1회는 같은 방문자의 화면 이동이 30분 넘게 끊기기 전까지입니다.</li>
              <li>기간 중 한 번이라도 로그인 상태였던 방문자는 로그인 방문자로 셉니다.</li>
              <li>알려진 봇과 관리자 화면을 연 브라우저는 제외합니다. 관리자가 쓰는 다른 기기·브라우저는 그곳에서 관리자 화면을 한 번 열어야 빠집니다. 모든 봇을 걸러내지는 못합니다.</li>
              <li>카카오톡 등 앱, 주소 직접 입력, 즐겨찾기는 &lsquo;직접·알 수 없음&rsquo;이 될 수 있습니다. 검색어는 수집하지 않습니다.</li>
              <li>광고·공유 링크 끝에 <code className="break-all">?utm_source=iboss&amp;utm_campaign=post1</code> 처럼 붙이면 어디서 왔는지 정확히 구분됩니다.</li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
