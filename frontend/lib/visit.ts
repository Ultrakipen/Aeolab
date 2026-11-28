/** 자체 방문 통계 전송 (수집 API: backend routers/visits.py). 실패해도 화면에는 영향이 없어야 한다. */

const VID_KEY = "aeolab_vid";
export const VISIT_OPTOUT_KEY = "aeolab_visit_optout";
let memoryVid = "";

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

function optedOut(): boolean {
  try {
    return window.localStorage.getItem(VISIT_OPTOUT_KEY) === "1";
  } catch {
    return false;
  }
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
  if (typeof window === "undefined" || navigator.webdriver || optedOut()) return;
  const vid = visitorId();
  const token = await accessToken();
  post({ vid, path, token, entry: Boolean(entry), ...(entry ?? {}) });
}

/** 관리자 화면을 연 브라우저는 이후 기록하지 않고, 이미 쌓인 기록도 지운다. */
export function excludeThisBrowser(): void {
  if (typeof window === "undefined" || optedOut()) return;
  const vid = visitorId();
  try {
    window.localStorage.setItem(VISIT_OPTOUT_KEY, "1");
  } catch {
    return;
  }
  post({ vid, exclude: true });
}
