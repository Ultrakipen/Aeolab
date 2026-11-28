"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";
import { sendVisit, startPageTimer, type VisitEntry } from "@/lib/visit";

/** 화면이 바뀔 때마다 자체 방문 통계에 기록. 관리자 화면은 보내지 않는다. */
export default function VisitTracker() {
  const pathname = usePathname();
  const lastPath = useRef<string | null>(null);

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
