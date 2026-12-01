"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, Loader2, RefreshCw } from "lucide-react";
import { Comparison } from "./Comparison";
import { Funnel } from "./Funnel";
import { LinkBuilder } from "./LinkBuilder";
import { StatusPanel, StatusSummary } from "./StatusPanel";
import { download, sessionsCsv } from "./csv";
import { ADMIN_PROXY, Card, Empty, duration, kst, num, type Count, type Session, type Summary } from "./shared";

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
const SUSPECTS = [{ value: "false", label: "의심 포함" }, { value: "true", label: "의심 제외" }];
const EXPORT_LIMIT = 5000;
// 행동의 구분값 중 영문 코드로 남는 것의 화면 표시
const STEP_LABELS: Record<string, string> = {
  typed: "가게 이름 입력", results: "검색 결과 나옴", empty: "검색 결과 없음", error: "검색 오류",
  selected: "가게 선택", manual: "직접 입력 선택", hero_button: "위쪽 시작 버튼", prefilled: "입력값 받고 도착",
  scan_error: "측정 오류", scan_limit: "하루 한도 도달",
};
const AREA_LABELS: Record<string, string> = { header: "상단", body: "본문", footer: "하단" };

function detailLabel(action: string, value: string): string {
  const [place, rest] = value.split("/");
  if (action === "trial_input_step") return `${place === "home" ? "첫 화면" : "체험"} ${STEP_LABELS[rest] ?? rest}`;
  if (action === "trial_link_click") return `${AREA_LABELS[place] ?? place} (${rest === "home" ? "첫 화면" : `/${rest}`})`;
  return value;
}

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
  if (!rows.length) return <Empty />;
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

/** 화면 이동과 행동을 시간 순으로 */
function Timeline({ session, labels }: { session: Session; labels: Summary["action_labels"] }) {
  const items = [
    ...session.pages.map((p) => ({ ts: p.ts, text: p.path, action: false, login: p.logged_in })),
    ...session.actions.map((a) => ({
      ts: a.ts, text: `${labels[a.name] ?? a.name}${a.detail ? ` (${a.detail})` : ""}`, action: true, login: false,
    })),
  ].sort((a, b) => a.ts - b.ts);
  return (
    <ol className="space-y-1 text-sm">
      {items.map((item, i) => (
        <li key={`${item.ts}-${i}`} className="flex gap-2">
          <span className="shrink-0 text-gray-600">{kst(item.ts, false)}</span>
          <span className={`break-all ${item.action ? "font-semibold text-emerald-800" : "text-gray-800"}`}>
            {item.action ? `행동: ${item.text}` : item.text}
          </span>
          {item.login && <span className="shrink-0 text-blue-700">로그인</span>}
        </li>
      ))}
      {session.page_count > session.pages.length && (
        <li className="text-gray-600">이후 {session.page_count - session.pages.length}개 화면 생략</li>
      )}
    </ol>
  );
}

function RecentVisits({ rows, labels }: { rows: Session[]; labels: Summary["action_labels"] }) {
  const [shown, setShown] = useState(20);
  if (!rows.length) return <Empty />;
  return (
    <>
      <ul className="divide-y divide-gray-100">
        {rows.slice(0, shown).map((s) => {
          const badge = (
            <span className="inline-flex flex-wrap gap-1">
              <span className={`rounded px-1.5 py-0.5 text-sm font-semibold ${s.logged_in ? "bg-blue-50 text-blue-700" : "bg-gray-100 text-gray-700"}`}>
                {s.logged_in ? "로그인" : "비로그인"}
              </span>
              {s.suspicious && <span className="rounded bg-amber-100 px-1.5 py-0.5 text-sm font-semibold text-amber-900">의심</span>}
              {s.no_signal && <span className="rounded border border-dashed border-gray-400 px-1.5 py-0.5 text-sm font-semibold text-gray-700">반응 없음</span>}
            </span>
          );
          const where = `${s.source}${s.utm_campaign ? ` (${s.utm_campaign})` : ""}`;
          const client = `${s.device} · ${s.browser} · ${s.os}${s.country ? ` · ${s.country}` : ""}`;
          const amount = `${s.page_count}화면${s.actions.length ? ` · 행동 ${s.actions.length}` : ""} · ${s.is_returning ? "재방문" : "신규"}`;
          return (
            <li key={`${s.visitor}-${s.start}`}>
              <details>
                <summary className="cursor-pointer py-3">
                  {/* PC: 한 줄 */}
                  <span className="hidden grid-cols-[7rem_7.5rem_minmax(0,1fr)_minmax(0,1.2fr)_11rem] items-center gap-2 align-middle text-sm md:inline-grid md:w-[calc(100%-1.5rem)]">
                    <span className="text-gray-700">{kst(s.start)}</span>
                    <span>{badge}</span>
                    <span className="truncate text-gray-900">{where}</span>
                    <span className="truncate text-gray-600">{client}</span>
                    <span className="text-right text-gray-600">{amount}</span>
                  </span>
                  {/* 모바일: 카드 */}
                  <span className="inline-block w-[calc(100%-1.5rem)] align-top text-sm md:hidden">
                    <span className="flex items-center justify-between gap-2"><span className="text-gray-700">{kst(s.start)}</span>{badge}</span>
                    <span className="mt-1 block break-all font-semibold text-gray-900">{where}</span>
                    <span className="block text-gray-600">{client}</span>
                    <span className="block text-gray-600">{amount}</span>
                  </span>
                </summary>
                <div className="mb-3 rounded-lg bg-gray-50 p-3">
                  <p className="mb-2 text-sm text-gray-600">
                    익명 방문자 {s.visitor}
                    {s.ref_host ? ` · 이전 사이트 ${s.ref_host}` : ""}
                    {s.utm_medium ? ` · 매체 ${s.utm_medium}` : ""}
                    {s.seconds ? ` · 화면을 본 시간 ${duration(s.seconds)}(측정된 만큼)` : ""}
                    {s.suspicious ? ` · 의심 이유: ${s.suspicious}` : ""}
                  </p>
                  <Timeline session={s} labels={labels} />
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
  return <BarList rows={data.sources.map((s) => ({ name: `${s.name} (${num(s.visitors)}명)`, count: s.sessions }))} />;
}

function PageTable({ data }: { data: Summary }) {
  const [all, setAll] = useState(false);
  if (!data.pages.length) return <Empty />;
  const time = (p: Summary["pages"][number]) =>
    p.median_seconds === null ? "측정 없음" : `${duration(p.median_seconds)}${p.timed_visits < 5 ? " (참고용)" : ""}`;
  return (
    <>
      <div className="hidden md:block">
        <table className="w-full table-fixed text-sm">
          <thead>
            <tr className="border-b border-gray-200 text-left text-gray-600">
              <th className="w-1/2 py-2 pr-3 font-medium">화면</th>
              <th className="px-2 py-2 text-right font-medium">본 횟수</th>
              <th className="px-2 py-2 text-right font-medium">방문자</th>
              <th className="px-2 py-2 text-right font-medium">본 시간(중간값)</th>
              <th className="px-2 py-2 text-right font-medium">측정된 방문</th>
            </tr>
          </thead>
          <tbody>
            {data.pages.map((p) => (
              <tr key={p.name} className="border-b border-gray-100">
                <td className="break-all py-2 pr-3 text-gray-900">{p.name}</td>
                <td className="px-2 py-2 text-right">{num(p.count)}</td>
                <td className="px-2 py-2 text-right">{num(p.visitors)}</td>
                <td className="px-2 py-2 text-right">{time(p)}</td>
                <td className="px-2 py-2 text-right">{num(p.timed_visits)} / {num(p.visits)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="space-y-2 md:hidden">
        {(all ? data.pages : data.pages.slice(0, 10)).map((p) => (
          <li key={p.name} className="rounded-lg border border-gray-100 p-3 text-sm">
            <div className="break-all font-semibold text-gray-900">{p.name}</div>
            <div className="text-gray-700">{num(p.count)}회 · {num(p.visitors)}명</div>
            <div className="text-gray-600">본 시간(중간값) {time(p)} · 측정 {num(p.timed_visits)} / {num(p.visits)}</div>
          </li>
        ))}
        {data.pages.length > 10 && (
          <li>
            <button type="button" onClick={() => setAll((v) => !v)}
              className="w-full rounded-lg border border-gray-200 py-2.5 text-sm text-gray-700">
              {all ? "접기" : `나머지 ${data.pages.length - 10}개 보기`}
            </button>
          </li>
        )}
      </ul>
    </>
  );
}

function Actions({ data }: { data: Summary }) {
  if (!data.actions.length) return <Empty />;
  return (
    <ul className="grid gap-x-6 md:grid-cols-2">
      {data.actions.map((a) => (
        <li key={a.name} className="border-b border-gray-100 py-2 text-sm">
          <div className="flex justify-between gap-3">
            <span className="font-semibold text-gray-900">{a.label}</span>
            <span className="shrink-0 text-gray-700">{num(a.count)}회 · {num(a.visitors)}명</span>
          </div>
          {a.details.length > 0 && (
            <div className="break-all text-gray-600">{a.details.map((d) => `${detailLabel(a.name, d.name)} ${num(d.count)}`).join(" · ")}</div>
          )}
        </li>
      ))}
    </ul>
  );
}

export default function AdminVisitorsClient() {
  const [days, setDays] = useState(7);
  const [audience, setAudience] = useState("all");
  const [device, setDevice] = useState("all");
  const [excludeSuspicious, setExcludeSuspicious] = useState("false");
  const [data, setData] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportNote, setExportNote] = useState("");

  const fetchSummary = useCallback(async (limit: number, signal?: AbortSignal): Promise<Summary> => {
    const qs = new URLSearchParams({
      path: "admin/visitors/summary", days: String(days), audience, device, limit: String(limit),
      exclude_suspicious: excludeSuspicious,
    });
    const res = await fetch(`${ADMIN_PROXY}?${qs}`, { signal, cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  }, [days, audience, device, excludeSuspicious]);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    setExportNote("");
    try {
      setData(await fetchSummary(100, signal));
      setLoading(false);
    } catch {
      if (signal?.aborted) return;
      setData(null);
      setError("방문 기록을 불러오지 못했습니다.");
      setLoading(false);
    }
  }, [fetchSummary]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function exportCsv() {
    setExporting(true);
    setExportNote("");
    try {
      const all = await fetchSummary(EXPORT_LIMIT);
      const day = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
      download(`aeolab-visits-${days}d-${day}.csv`, sessionsCsv(all.recent, all.action_labels));
      setExportNote(all.totals.sessions > all.recent.length
        ? `전체 ${num(all.totals.sessions)}건 중 최근 ${num(all.recent.length)}건만 담았습니다. 기간을 줄여 다시 받으세요.`
        : `${num(all.recent.length)}건을 내려받았습니다. 내려받은 파일은 90일이 지나면 직접 삭제해 주세요.`);
    } catch {
      setExportNote("CSV를 만들지 못했습니다.");
    } finally {
      setExporting(false);
    }
  }

  const button = "flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-gray-900 md:text-2xl">방문 통계</h1>
        <div className="flex gap-2">
          <button type="button" onClick={() => void exportCsv()} disabled={exporting || !data?.totals.sessions} className={button}>
            <Download className="h-4 w-4" />CSV 받기
          </button>
          <button type="button" onClick={() => void load()} disabled={loading} className={button}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />새로고침
          </button>
        </div>
      </div>
      {exportNote && <p role="status" className="text-sm text-gray-700">{exportNote}</p>}

      <div className="flex flex-col gap-2 md:flex-row md:flex-wrap">
        <Segment label="기간" options={PERIODS} value={days} onChange={setDays} />
        <Segment label="로그인 여부" options={AUDIENCES} value={audience} onChange={setAudience} />
        <Segment label="기기" options={DEVICES} value={device} onChange={setDevice} />
        <Segment label="의심 접속" options={SUSPECTS} value={excludeSuspicious} onChange={setExcludeSuspicious} />
      </div>

      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {loading && !data && (
        <div className="flex justify-center py-16"><Loader2 className="h-6 w-6 animate-spin text-gray-500" /></div>
      )}

      {data && (
        <div className={`space-y-4 ${loading ? "opacity-60" : ""}`}>
          <StatusSummary data={data} />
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
            <Stat label="의심 접속(방문)" value={data.totals.suspicious_sessions} sub={data.totals.suspicious_excluded ? "지금은 빼고 보는 중" : "표시만 하고 통계에는 포함"} />
            {data.totals.no_signal_sessions !== undefined && (
              <Stat label="반응 기록 없는 한 화면 방문" value={data.totals.no_signal_sessions}
                sub="의심 외 · 자동 접속인지 알 수 없어 포함" />
            )}
          </div>

          <Funnel data={data} />
          <Comparison data={data} />

          <div className="grid gap-4 md:grid-cols-2">
            <Card title="날짜별 방문자"><DailyChart rows={data.daily} /></Card>
            <Card title="시간대별 방문" note="방문을 시작한 시각 (한국 시간)"><HourChart rows={data.hourly} /></Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card title="유입 경로" note="방문 횟수 기준"><Sources data={data} /></Card>
            <Card title="링크 캠페인" note="utm_campaign 을 붙인 링크로 들어온 방문"><BarList rows={data.campaigns} /></Card>
          </div>

          <LinkBuilder />

          <Card title="한 일" note="화면에서 한 행동(정해진 항목만 기록, 검색어·입력 내용은 저장하지 않음)"><Actions data={data} /></Card>

          <Card title="화면별 조회와 본 시간"
            note="화면이 보이던 시간만 잽니다. 브라우저가 갑자기 닫히면 빠질 수 있고, 켜 두고 자리를 비운 시간은 포함될 수 있습니다.">
            <PageTable data={data} />
          </Card>

          <div className="grid gap-4 md:grid-cols-3">
            <Card title="PC·모바일"><BarList rows={data.devices} /></Card>
            <Card title="브라우저"><BarList rows={data.browsers} /></Card>
            <Card title="운영체제"><BarList rows={data.os} /></Card>
          </div>

          <div className={`grid gap-4 ${data.countries.length ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
            <Card title="처음 들어온 화면"><BarList rows={data.entry_pages} /></Card>
            <Card title="마지막으로 본 화면"><BarList rows={data.exit_pages} /></Card>
            {data.countries.length > 0 && <Card title="국가" note="확인된 방문만"><BarList rows={data.countries} /></Card>}
          </div>

          <Card title="최근 방문" note="최근 100건. 누르면 화면 이동과 행동을 순서대로 볼 수 있습니다.">
            <RecentVisits key={`${days}-${audience}-${device}-${excludeSuspicious}`} rows={data.recent} labels={data.action_labels} />
          </Card>

          <StatusPanel data={data} />

          <div className="rounded-xl bg-gray-100 p-4 text-sm leading-relaxed text-gray-700">
            <p className="font-semibold text-gray-900">숫자를 읽을 때</p>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              <li>방문자 수는 브라우저 기준 추정치입니다. 같은 사람이 기기·브라우저를 바꾸면 따로 세고, 저장 정보를 지우면 신규로 셉니다.</li>
              <li>방문 1회는 같은 방문자의 화면 이동이 30분 넘게 끊기기 전까지입니다.</li>
              <li>기간 중 한 번이라도 로그인 상태였던 방문자는 로그인 방문자로 셉니다.</li>
              <li>알려진 봇과 관리자 화면을 연 브라우저는 제외합니다. 모든 봇을 걸러내지는 못합니다.</li>
              <li>&lsquo;의심&rsquo;은 1분 안에 15화면 이상 또는 한 방문에 100화면 이상인 접속, 또는 3분 안에 서로 다른 새 방문자 4명 이상이 반응(본 시간·행동) 없이 한 화면씩 직접 접속한 묶음입니다. 확정이 아닌 잠정 기준이라 기본은 포함하고, 위에서 골라 빼고 볼 수 있습니다.</li>
              <li>카카오톡 등 앱, 주소 직접 입력, 즐겨찾기는 &lsquo;직접·알 수 없음&rsquo;이 될 수 있습니다. 검색어는 수집하지 않습니다.</li>
              <li>접속 국가는 현재 확인하지 않습니다. 도메인이 국가 정보를 붙여 주는 중계(Cloudflare 프록시)를 거치지 않고 서버로 바로 연결됩니다.</li>
              <li>행동 기록은 방문자의 브라우저가 보낸 값이라 빠지거나 조작될 수 있습니다.</li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
