"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import { sendVisit, startPageTimer, type VisitEntry } from "@/lib/visit";
import { trackEvent } from "@/lib/analytics";

/** '링크 위치/출발 화면' — 출발 화면은 주소의 첫 조각만(첫 화면은 home) */
function trialLinkOrigin(anchor: Element, pathname: string): string {
  const area = anchor.closest("header") ? "header" : anchor.closest("footer") ? "footer" : "body";
  const first = pathname.split("/")[1] || "home";
  return `${area}/${/^[a-z0-9-]{1,30}$/.test(first) ? first : "other"}`;
}

/** 화면이 바뀔 때마다 자체 방문 통계에 기록. 관리자 화면은 보내지 않는다. */
export default function VisitTracker() {
  const pathname = usePathname();
  const lastPath = useRef<string | null>(null);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const anchor = (e.target as Element | null)?.closest?.('a[href="/trial"], a[href^="/trial?"]');
      const path = window.location.pathname;
      if (!anchor || path === "/admin" || path.startsWith("/admin/") || path === "/trial") return;
      trackEvent("trial_link_click", { from: trialLinkOrigin(anchor, path) });
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  useEffect(() => {
    if (!pathname || lastPath.current === pathname) return;
    const isFirst = lastPath.current === null;
    lastPath.current = pathname;
    const isAdmin = pathname === "/admin" || pathname.startsWith("/admin/");
    startPageTimer(isAdmin ? null : pathname);
    if (isAdmin) return;

    let entry: VisitEntry | undefined;
    if (isFirst) {
      const q = new URLSearchParams(window.location.search);
      entry = {
        ref: document.referrer || undefined,
        utm_source: q.get("utm_source") ?? q.get("ref") ?? undefined,
        utm_medium: q.get("utm_medium") ?? undefined,
        utm_campaign: q.get("utm_campaign") ?? undefined,
      };
    }
    void sendVisit(pathname, entry);
  }, [pathname]);

  return null;
}
