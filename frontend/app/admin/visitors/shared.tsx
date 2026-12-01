/** 방문 통계 화면의 공용 타입·표시 조각 */

export const ADMIN_PROXY = "/api/admin-proxy";

export interface Count { name: string; count: number }
export interface Action { ts: number; name: string; detail: string | null; path: string }
export interface Session {
  start: number; end: number; logged_in: boolean; source: string; ref_host: string | null;
  utm_medium: string | null; utm_campaign: string | null; device: string; browser: string; os: string;
  country: string | null; visitor: string; is_returning: boolean; page_count: number;
  pages: { ts: number; path: string; logged_in: boolean }[];
  actions: Action[]; seconds: number | null; suspicious: string | null; no_signal?: boolean;
}
export type Stages = { visitors: number } & Record<string, number>;
export interface Numbers {
  visitors: number; member_visitors: number; sessions: number; pageviews: number;
  trial_start: number; trial_complete: number; signup_complete: number; subscription_active: number;
}
export interface Health {
  last_pageview: number | null; last_action: number | null; today_pageviews: number; today_actions: number;
  today_times: number; page_cap: number; extra_cap: number; excluded_browsers: number; last_backup: number | null;
  unmatched_actions: number; since_restart: number; counts: Record<string, number>;
  last_error: { ts: number; type: string } | null; admin_email_configured: boolean;
}
export interface Summary {
  enabled: boolean; truncated: boolean; collecting_since: number | null; generated_at: number; retention_days: number;
  health: Health;
  totals: {
    visitors: number; member_visitors: number; guest_visitors: number; new_visitors: number; returning_visitors: number;
    sessions: number; member_sessions: number; pageviews: number; single_page_sessions: number; active_now: number;
    suspicious_sessions: number; suspicious_excluded?: boolean; no_signal_sessions?: number;
  };
  comparison: { current: Numbers; previous: Numbers | null; note: string | null; previous_from: number; previous_to: number };
  daily: { date: string; member: number; guest: number; sessions: number; pageviews: number }[];
  hourly: { hour: number; sessions: number }[];
  funnel: { total: Stages; by_source: (Stages & { name: string })[] };
  sources: { name: string; sessions: number; visitors: number }[];
  actions: { name: string; label: string; count: number; visitors: number; details: Count[] }[];
  action_labels: Record<string, string>;
  pages: { name: string; count: number; visitors: number; visits: number; timed_visits: number; median_seconds: number | null }[];
  devices: Count[]; browsers: Count[]; os: Count[]; countries: Count[];
  entry_pages: Count[]; exit_pages: Count[]; campaigns: Count[];
  recent: Session[];
}

export const kst = (ts: number, withDate = true) =>
  new Date(ts * 1000).toLocaleString("ko-KR", {
    timeZone: "Asia/Seoul", hour12: false, hour: "2-digit", minute: "2-digit",
    ...(withDate ? { month: "numeric", day: "numeric" } : {}),
  });
export const num = (n: number) => n.toLocaleString("ko-KR");
export const duration = (seconds: number) =>
  seconds < 60 ? `${seconds}초` : `${Math.floor(seconds / 60)}분 ${seconds % 60}초`;

export function Card({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="min-w-0 rounded-xl border border-gray-200 bg-white p-4 md:p-5">
      <h2 className="text-base font-bold text-gray-900">{title}</h2>
      {note && <p className="mt-0.5 text-sm text-gray-600">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export const Empty = () => <p className="text-sm text-gray-600">해당 기록 없음</p>;
