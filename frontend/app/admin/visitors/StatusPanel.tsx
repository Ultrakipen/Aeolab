"use client";

import { useSyncExternalStore } from "react";
import { VISIT_OPTOUT_EVENT, excludeThisBrowser, includeThisBrowser, isThisBrowserExcluded } from "@/lib/visit";
import { Card, kst, num, type Summary } from "./shared";

function subscribe(onChange: () => void) {
  window.addEventListener(VISIT_OPTOUT_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(VISIT_OPTOUT_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3 border-b border-gray-100 py-1.5">
      <dt className="text-gray-600">{label}</dt>
      <dd className="text-right text-gray-900">{value}</dd>
    </div>
  );
}

export function collectionWarnings(data: Summary): string[] {
  const h = data.health;
  const c = (key: string) => h.counts[key] ?? 0;
  const near = (n: number, cap: number) => n >= cap * 0.8;
  const warnings: string[] = [];
  if (!data.enabled) warnings.push("수집이 꺼져 있습니다 (VISIT_TRACKING_ENABLED=false). 새 방문은 기록되지 않습니다.");
  if (c("error") > 0) warnings.push(`저장에 실패한 요청이 ${num(c("error"))}건 있습니다${h.last_error ? ` (마지막 ${kst(h.last_error.ts)}, ${h.last_error.type})` : ""}. 서버 로그를 확인하세요.`);
  if (near(h.today_pageviews, h.page_cap)) warnings.push(`오늘 화면 기록이 상한의 80%를 넘었습니다 (${num(h.today_pageviews)} / ${num(h.page_cap)}). 상한을 넘으면 실제 방문도 빠집니다.`);
  if (near(h.today_actions, h.extra_cap) || near(h.today_times, h.extra_cap)) warnings.push(`오늘 행동 또는 머문 시간 기록이 상한(${num(h.extra_cap)})의 80%를 넘었습니다.`);
  if (c("rate_limited") > 0) warnings.push(`요청이 몰려 건너뛴 기록이 ${num(c("rate_limited"))}건 있습니다.`);
  if (!h.admin_email_configured) warnings.push("서버에 관리자 이메일 설정(ADMIN_EMAILS)이 없어, 다른 기기에서 관리자로 로그인한 접속이 통계에 섞일 수 있습니다.");
  if (data.collecting_since && data.generated_at - data.collecting_since > 2 * 86400 && (!h.last_backup || data.generated_at - h.last_backup > 2 * 86400)) {
    warnings.push("최근 2일 안에 만든 방문 기록 백업이 없습니다.");
  }
  if (data.truncated) warnings.push("기록이 너무 많아 최근 것만 집계했습니다. 기간을 줄여 주세요.");
  return warnings;
}

export function StatusSummary({ data }: { data: Summary }) {
  const count = collectionWarnings(data).length;
  const last = data.health.last_pageview;
  return (
    <a href="#collect-status"
      className={`block rounded-lg p-3 text-sm underline-offset-2 hover:underline ${count ? "bg-amber-50 font-semibold text-amber-900" : "bg-white text-gray-700 border border-gray-200"}`}>
      마지막 방문 기록 {last ? kst(last) : "아직 없음"} · {count ? `수집 상태에 확인할 항목 ${count}개` : "수집 경고 없음"} · 자세히 보기
    </a>
  );
}

export function StatusPanel({ data }: { data: Summary }) {
  const h = data.health;
  const excluded = useSyncExternalStore(subscribe, isThisBrowserExcluded, () => false);
  const c = (key: string) => h.counts[key] ?? 0;
  const warnings = collectionWarnings(data);

  return (
    <div id="collect-status">
    <Card title="수집 상태" note="0건일 때 방문이 없는 것인지 기록이 안 되는 것인지 여기서 확인합니다.">
      {warnings.map((w) => (
        <p key={w} role="status" className="mb-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">{w}</p>
      ))}
      <div className="grid gap-x-6 text-sm md:grid-cols-2">
        <dl>
          <Row label="마지막 화면 기록" value={h.last_pageview ? kst(h.last_pageview) : "아직 없음"} />
          <Row label="마지막 행동 기록" value={h.last_action ? kst(h.last_action) : "아직 없음"} />
          <Row label="오늘 저장 (화면 · 행동 · 머문 시간)" value={`${num(h.today_pageviews)} · ${num(h.today_actions)} · ${num(h.today_times)}`} />
          <Row label="마지막 백업 (매일 05:40)" value={h.last_backup ? kst(h.last_backup) : "아직 없음"} />
        </dl>
        <dl>
          <Row label={`서버 재시작(${kst(h.since_restart)}) 이후 받은 요청`} value={num(c("received"))} />
          <Row label="그중 저장" value={num(c("saved"))} />
          <Row label="제외: 봇 · 다른 사이트 · 형식 오류" value={`${num(c("bot"))} · ${num(c("foreign_origin"))} · ${num(c("invalid"))}`} />
          <Row label="건너뜀: 제외 브라우저 · 상한 · 몰림" value={`${num(c("excluded"))} · ${num(c("cap"))} · ${num(c("rate_limited"))}`} />
          <Row label="제외 등록된 브라우저" value={num(h.excluded_browsers)} />
        </dl>
      </div>
      <div className="mt-4 flex flex-col gap-2 rounded-lg bg-gray-50 p-3 md:flex-row md:items-center md:justify-between">
        <p className="text-sm text-gray-800">
          <b>이 브라우저: {excluded ? "통계에서 제외 중" : "통계에 포함 (시험용)"}</b>
          <span className="block text-gray-600">
            {excluded
              ? "직접 시험하려면 포함으로 바꾼 뒤, 로그아웃 상태로 사이트를 둘러보세요. 관리자 계정으로 로그인한 접속은 계속 제외될 수 있습니다."
              : "시험이 끝나면 다시 제외하세요. 그동안 남긴 시험 기록도 함께 지워집니다."}
          </span>
        </p>
        <button type="button" onClick={() => (excluded ? includeThisBrowser() : excludeThisBrowser(true))}
          className="shrink-0 rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-sm font-semibold text-gray-800 hover:bg-gray-100">
          {excluded ? "시험용으로 포함하기" : "다시 제외하기"}
        </button>
      </div>
    </Card>
    </div>
  );
}
