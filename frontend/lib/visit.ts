/** 자체 방문 통계 전송 (수집 API: backend routers/visits.py). 실패해도 화면에는 영향이 없어야 한다. */

const VID_KEY = "aeolab_vid";
/** "1" 제외 중 · "0" 관리자가 시험하려고 일부러 포함 · 없음 일반 방문자 */
export const VISIT_OPTOUT_KEY = "aeolab_visit_optout";
export const VISIT_OPTOUT_EVENT = "aeolab-visit-optout";
let memoryVid = "";

/**
 * 우리 서버에 남기는 행동: 이름 → 함께 보내는 값 하나의 키(null 이면 값 없음).
 * 검색어·입력한 답·식별번호·점수는 넣지 않는다. backend/services/visit_store.py 의 ACTIONS 와 같아야 한다.
 */
export const VISIT_ACTIONS: Record<string, string | null> = {
  trial_start: "industry",
  trial_complete: "category",
  trial_scan_abort: "step_index",
  signup_complete: "method",
  subscription_active: "plan",
  cta_click: "location",
  trial_signup_cta_click: "location",
  trial_tab_view: "tab",
  trial_board_open: "board",
  trial_priority_more_click: null,
  trial_direct_check: "channel",
  trial_helpful: "answer",
  claim_gate_shown: null,
  claim_submitted: null,
  claim_success: null,
  claim_attached: null,
  plan_recommend_select: "plan",
  plan_recommender_cta_click: "plan",
  pricing_anchor_view: null,
  mobile_floating_cta_click: "page",
  kakao_share_click: null,
  calculator_used: "tool",
  onboarding_action_business_registered: null,
  onboarding_action_onboarding_completed: null,
  trial_input_step: "step",
  trial_link_click: "from",
  scroll_depth: "percent",
  landing_section_view: "section_index",
};

function randomId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}

/** 브라우저가 만든 난수 id — 이름·계정과 연결하지 않는다. */
function visitorId(): string {
  try {
    let id = window.localStorage.getItem(VID_KEY);
    if (!id) {
      id = randomId();
      window.localStorage.setItem(VID_KEY, id);
    }
    return id;
  } catch {
    memoryVid = memoryVid || randomId();
    return memoryVid;
  }
}

function optOutFlag(): string | null {
  try {
    return window.localStorage.getItem(VISIT_OPTOUT_KEY);
  } catch {
    return null;
  }
}

function silenced(): boolean {
  return typeof window === "undefined" || navigator.webdriver || optOutFlag() === "1";
}

/** 관리자 화면에서 '이 브라우저'의 상태를 보여주기 위한 값 */
export function isThisBrowserExcluded(): boolean {
  return typeof window !== "undefined" && optOutFlag() === "1";
}

function post(payload: Record<string, unknown>): void {
  void fetch("/api/visit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    keepalive: true,
  }).catch(() => {});
}

/** 로그인 쿠키가 있을 때만 로그인 라이브러리를 불러온다(비로그인 첫 화면이 무거워지지 않게). */
async function accessToken(): Promise<string | undefined> {
  if (!/(^|;\s*)sb-[^=]+-auth-token/.test(document.cookie)) return undefined;
  try {
    const { getSafeSession } = await import("@/lib/supabase/client");
    return (await getSafeSession())?.access_token;
  } catch {
    return undefined;
  }
}

export interface VisitEntry {
  ref?: string;
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
}

/** entry 는 페이지를 새로 연 첫 화면에서만 넘긴다(유입 경로). */
export async function sendVisit(path: string, entry?: VisitEntry): Promise<void> {
  if (silenced()) return;
  const vid = visitorId();
  const token = await accessToken();
  post({ vid, path, token, entry: Boolean(entry), ...(entry ?? {}) });
}

/** 허용 목록에 있는 행동만 보낸다. 페이지를 벗어나는 순간에도 가야 하므로 기다리지 않는다. */
export function sendVisitAction(name: string, params?: Record<string, unknown>): void {
  if (silenced() || !Object.prototype.hasOwnProperty.call(VISIT_ACTIONS, name)) return;
  const path = window.location.pathname;
  if (path === "/admin" || path.startsWith("/admin/")) return;
  const key = VISIT_ACTIONS[name];
  const value = key ? params?.[key] : undefined;
  const detail = typeof value === "string" || typeof value === "number" ? value : undefined;
  post({ vid: visitorId(), kind: "action", name, detail, path });
}

// ── 화면에 머문 시간(화면이 보이는 동안만) ─────────────────────────────
let timed: { path: string; since: number | null } | null = null;
let listening = false;

function flushTime(keepRunning: boolean): void {
  if (!timed || timed.since === null) return;
  const now = performance.now();
  const seconds = Math.round((now - timed.since) / 1000);
  timed.since = keepRunning ? now : null;
  if (seconds >= 1 && !silenced()) post({ vid: visitorId(), kind: "time", path: timed.path, seconds });
}

function resumeTime(): void {
  if (timed && timed.since === null && document.visibilityState === "visible") timed.since = performance.now();
}

/** 화면이 바뀔 때마다 호출. null 이면 재지 않는다(관리자 화면). */
export function startPageTimer(path: string | null): void {
  if (typeof window === "undefined") return;
  flushTime(false);
  timed = path ? { path, since: document.visibilityState === "visible" ? performance.now() : null } : null;
  if (listening) return;
  listening = true;
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushTime(false);
    else resumeTime();
  });
  window.addEventListener("pagehide", () => flushTime(false));
  window.addEventListener("pageshow", resumeTime);
}

// ── 관리자·시험 브라우저 ───────────────────────────────────────────────
function setFlag(value: "0" | "1"): boolean {
  try {
    window.localStorage.setItem(VISIT_OPTOUT_KEY, value);
  } catch {
    return false;
  }
  window.dispatchEvent(new Event(VISIT_OPTOUT_EVENT));
  return true;
}

/**
 * 이 브라우저를 이후 기록하지 않고, 이미 쌓인 기록도 지운다.
 * 자동 호출(force=false)은 관리자가 '시험용으로 포함'을 고른 브라우저는 건드리지 않는다.
 */
export function excludeThisBrowser(force = false): void {
  if (typeof window === "undefined") return;
  const flag = optOutFlag();
  if (flag === "1" || (flag === "0" && !force)) return;
  const vid = visitorId();
  // 서버는 관리자 로그인 토큰이 있는 제외 요청만 받는다(없으면 누구나 제외 목록을 채울 수 있다). 관리자 화면은 로그인 상태다.
  if (setFlag("1")) void accessToken().then((token) => post({ vid, exclude: true, token }));
}

/** 시험용으로 다시 포함. 서버가 옛 id 를 계속 막으므로 새 id 를 만든다. */
export function includeThisBrowser(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(VID_KEY);
  } catch {
    return;
  }
  memoryVid = "";
  setFlag("0");
}
