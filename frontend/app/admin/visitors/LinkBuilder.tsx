"use client";

import { useState } from "react";
import { Card } from "./shared";

const SITE = "https://aeolab.co.kr";
const SOURCES = [
  { value: "iboss", label: "아이보스" }, { value: "naver_blog", label: "네이버 블로그" },
  { value: "naver_cafe", label: "네이버 카페" }, { value: "kakao", label: "카카오톡" },
  { value: "instagram", label: "인스타그램" }, { value: "youtube", label: "유튜브" },
  { value: "email", label: "이메일" }, { value: "custom", label: "직접 입력" },
];
const PAGES = [
  { value: "/", label: "첫 화면" }, { value: "/trial", label: "무료 체험" }, { value: "/pricing", label: "요금제" },
  { value: "/tools", label: "사장님 계산기" }, { value: "/area", label: "우리 동네 상권" },
  { value: "/support-programs", label: "지원사업 공고" }, { value: "custom", label: "직접 입력" },
];

/** 서버가 버리지 않는 글자만: 공백은 '-', 그 밖의 기호는 제거, 60자까지 */
const tidy = (text: string) => text.trim().replace(/\s+/g, "-").replace(/[^0-9A-Za-z가-힣_\-]/g, "").slice(0, 60);
/** 서버의 전화번호 판정과 같은 형식 — 해당하면 그 값은 저장되지 않는다 */
const looksPhone = (text: string) =>
  /(^|\D)(0\d{1,2}[- .]?\d{3,4}[- .]?\d{4}|82[- .]?1\d[- .]?\d{3,4}[- .]?\d{4}|1[568]\d{2}[- .]\d{4})(?!\d)/.test(text);

const field = "mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-sm text-gray-900";

export function LinkBuilder() {
  const [page, setPage] = useState("/");
  const [customPage, setCustomPage] = useState("");
  const [source, setSource] = useState("iboss");
  const [customSource, setCustomSource] = useState("");
  const [campaign, setCampaign] = useState("");
  const [copied, setCopied] = useState<"" | "ok" | "fail">("");

  const path = page === "custom" ? customPage.trim() : page;
  const src = tidy(source === "custom" ? customSource : source);
  const name = tidy(campaign);
  let problem = "";
  if (!path.startsWith("/") || path.startsWith("//") || /[?#\s]/.test(path)) problem = "화면 주소는 /blog/글주소 처럼 / 로 시작하고 ? # 공백이 없어야 합니다.";
  else if (!src) problem = "게시할 곳을 입력하세요.";
  else if (looksPhone(src) || looksPhone(name)) problem = "전화번호 형식의 값은 통계에 저장되지 않습니다. 다른 이름을 쓰세요.";
  const query = new URLSearchParams({ utm_source: src, ...(name ? { utm_campaign: name } : {}) }).toString();
  const link = problem ? "" : `${SITE}${encodeURI(path)}?${query}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied("ok");
    } catch {
      setCopied("fail");
    }
  }

  return (
    <Card title="홍보 링크 만들기" note="글이나 메시지에 이 링크를 붙이면 어디서 온 방문인지 구분됩니다.">
      <div className="grid gap-3 md:grid-cols-3" onChange={() => setCopied("")}>
        <label className="text-sm font-medium text-gray-800">
          열릴 화면
          <select className={field} value={page} onChange={(e) => setPage(e.target.value)}>
            {PAGES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
          </select>
          {page === "custom" && <input className={field} aria-label="화면 주소" placeholder="/blog/글주소" value={customPage} onChange={(e) => setCustomPage(e.target.value)} />}
        </label>
        <label className="text-sm font-medium text-gray-800">
          게시할 곳
          <select className={field} value={source} onChange={(e) => setSource(e.target.value)}>
            {SOURCES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          {source === "custom" && <input className={field} aria-label="게시할 곳 이름" placeholder="예: 사장님커뮤니티" value={customSource} onChange={(e) => setCustomSource(e.target.value)} />}
        </label>
        <label className="text-sm font-medium text-gray-800">
          글 이름 (선택)
          <input className={field} placeholder="예: 첫소개글-1128" value={campaign} onChange={(e) => setCampaign(e.target.value)} />
        </label>
      </div>
      {problem ? <p className="mt-3 text-sm text-amber-800">{problem}</p> : (
        <div className="mt-3 flex flex-col gap-2 md:flex-row md:items-center">
          <code className="min-w-0 flex-1 break-all rounded-lg bg-gray-50 p-3 text-sm text-gray-900">{link}</code>
          <button type="button" onClick={() => void copy()} className="shrink-0 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700">
            링크 복사
          </button>
        </div>
      )}
      <p role="status" className="mt-1 text-sm text-gray-700">
        {copied === "ok" ? "복사했습니다." : copied === "fail" ? "복사하지 못했습니다. 링크를 직접 선택해 복사하세요." : ""}
      </p>
    </Card>
  );
}
