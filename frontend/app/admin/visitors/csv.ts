import { duration, type Session, type Summary } from "./shared";

/** 유입 주소·utm 은 방문자가 마음대로 넣을 수 있다 — 표 프로그램이 수식으로 실행하지 않게 막는다. */
export function csvCell(value: string | number): string {
  let text = String(value);
  if (typeof value === "string" && /^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

const stamp = (ts: number) => new Date(ts * 1000).toLocaleString("sv-SE", { timeZone: "Asia/Seoul" });

export function sessionsCsv(sessions: Session[], labels: Summary["action_labels"]): string {
  const header = ["방문 시작(한국 시간)", "마지막 화면 시각", "로그인", "익명 방문자", "신규·재방문", "유입 경로", "이전 사이트",
    "utm 매체", "utm 캠페인", "기기", "브라우저", "운영체제", "국가", "본 화면 수", "화면을 본 시간(측정분)", "의심 접속",
    "화면 이동", "행동"];
  const lines = sessions.map((s) => [
    stamp(s.start), stamp(s.end), s.logged_in ? "로그인" : "비로그인", s.visitor, s.is_returning ? "재방문" : "신규",
    s.source, s.ref_host ?? "", s.utm_medium ?? "", s.utm_campaign ?? "", s.device, s.browser, s.os, s.country ?? "",
    s.page_count, s.seconds ? duration(s.seconds) : "", s.suspicious ?? "",
    s.pages.map((p) => p.path).join(" > ") + (s.page_count > s.pages.length ? " > (이후 생략)" : ""),
    s.actions.map((a) => `${labels[a.name] ?? a.name}${a.detail ? `(${a.detail})` : ""}`).join(" > "),
  ]);
  // BOM: 엑셀에서 한글이 깨지지 않게
  return "﻿" + [header, ...lines].map((row) => row.map(csvCell).join(",")).join("\r\n");
}

export function download(filename: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
