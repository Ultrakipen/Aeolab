"use client";

import { useState, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { SiteFooter } from "@/components/common/SiteFooter";
import { AuthNavControlClient } from "@/components/common/AuthNavControlClient";
import { trialScan, searchTrialBusiness, ApiError } from "@/lib/api";
import { trackTrialStart, trackTrialInput } from "@/lib/analytics";
import { mapNaverCategory, FLAT_CATEGORY_MAP } from "@/lib/categories";
import { getBriefingEligibility } from "@/lib/userGroup";
import { useBriefingCategories } from "@/lib/useBriefingCategories";
import { parseNaverPlaceUrl } from "@/lib/naverPlaceUrl";
import { shortRegionFromAddress, keywordFromNaverCategory, neighborhoodSuggestion, loadHandoffCandidate } from "@/lib/trialAutofill";
import { getSafeSession } from "@/lib/supabase/client";
import type {
  TrialScanResult,
  TrialBusinessCandidate,
} from "@/types";
import TrialInputStep from "./components/TrialInputStep";
import TrialFindStep from "./components/TrialFindStep";
import TrialScanningStep from "./components/TrialScanningStep";
import TrialResultStep from "./components/TrialResultStep";
import type {
  Step,
  BusinessType,
  TrialFormState,
  ManualKind,
} from "./components/TrialSharedTypes";

// ── 모듈 레벨 상수 ────────────────────────────────────────────────────
const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

// ── 결과 캐시 (sessionStorage + localStorage fallback) ────────────────
const RESULT_CACHE_KEY = "trial_result_cache";
const RESULT_CACHE_TTL_MS = 24 * 60 * 60 * 1000; // 24시간

interface TrialResultCache {
  result: TrialScanResult;
  selectedCategory: string;
  selectedTags: string[];
  form: TrialFormState;
  businessType: BusinessType;
  hasFaq: boolean;
  hasRecentPost: boolean;
  hasIntro: boolean;
  // 사장님이 직접 답한 값인지(true) 못 답한 기본값(false→없음으로 저장됨)인지 구분한다 — 옛 캐시에는 없어 "답 안 함"으로 본다
  introAnswered?: boolean;
  postAnswered?: boolean;
  cachedAt: number;
}

function saveResultCache(payload: Omit<TrialResultCache, "cachedAt">): void {
  if (typeof window === "undefined") return;
  const cache: TrialResultCache = { ...payload, cachedAt: Date.now() };
  const json = JSON.stringify(cache);
  try { sessionStorage.setItem(RESULT_CACHE_KEY, json); } catch { /* 무시 */ }
  try { localStorage.setItem(RESULT_CACHE_KEY, json); } catch { /* 무시 */ }
}

function loadResultCache(): TrialResultCache | null {
  if (typeof window === "undefined") return null;
  for (const storage of [sessionStorage, localStorage]) {
    try {
      const raw = storage.getItem(RESULT_CACHE_KEY);
      if (!raw) continue;
      const cache: TrialResultCache = JSON.parse(raw);
      if (Date.now() - cache.cachedAt > RESULT_CACHE_TTL_MS) {
        storage.removeItem(RESULT_CACHE_KEY);
        continue;
      }
      return cache;
    } catch { /* 무시 */ }
  }
  return null;
}

function clearResultCache(): void {
  if (typeof window === "undefined") return;
  try { sessionStorage.removeItem(RESULT_CACHE_KEY); } catch { /* 무시 */ }
  try { localStorage.removeItem(RESULT_CACHE_KEY); } catch { /* 무시 */ }
}

// ── 상수 ───────────────────────────────────────────────────────────────
const SCAN_STEPS_LOCATION = [
  "네이버 검색 순위 확인 중...",
  "ChatGPT에 손님처럼 50번 질문 중...",
  "업종 키워드 분석 중...",
  "경쟁 가게 블로그 건수 집계 중...",
  "결과 정리 중...",
];

const SCAN_STEPS_NON_LOCATION = [
  "웹사이트 검색 노출 분석 중...",
  "ChatGPT에 손님처럼 50번 질문 중...",
  "업종 키워드 분석 중...",
  "경쟁 가게 비교 중...",
  "결과 정리 중...",
];

const TRIAL_LS_KEY = "aeolab_trial_v2";
const TRIAL_DAY_MS = 24 * 60 * 60 * 1000;
const TRIAL_DAY_LIMIT = 3; // 1일 3회 — 운영값 (CLAUDE.md 코드리뷰 체크리스트)

// ── 무료 체험 횟수 관리 ────────────────────────────────────────────────
interface TrialStore {
  count: number;
  resetAt: number;
}

function loadTrialStore(): TrialStore {
  if (typeof window === "undefined")
    return { count: 0, resetAt: Date.now() + TRIAL_DAY_MS };
  try {
    const raw = localStorage.getItem(TRIAL_LS_KEY);
    if (!raw) return { count: 0, resetAt: Date.now() + TRIAL_DAY_MS };
    const store: TrialStore = JSON.parse(raw);
    if (Date.now() > store.resetAt)
      return { count: 0, resetAt: Date.now() + TRIAL_DAY_MS };
    return store;
  } catch {
    return { count: 0, resetAt: Date.now() + TRIAL_DAY_MS };
  }
}

function recordTrialUse(): void {
  if (typeof window === "undefined") return;
  const store = loadTrialStore();
  store.count += 1;
  localStorage.setItem(TRIAL_LS_KEY, JSON.stringify(store));
}

function getTrialCooldownRemaining(): number {
  const store = loadTrialStore();
  if (store.count < TRIAL_DAY_LIMIT) return 0;
  return Math.max(0, store.resetAt - Date.now());
}

function formatCooldown(ms: number): string {
  const h = Math.floor(ms / 3_600_000);
  const m = Math.floor((ms % 3_600_000) / 60_000);
  return h > 0 ? `${h}시간 ${m}분` : `${m}분`;
}

// ── 메인 페이지 ────────────────────────────────────────────────────────
export default function TrialPage() {
  const searchParams = useSearchParams();
  const briefingCats = useBriefingCategories();

  // ── 핵심 state ──────────────────────────────────────────────────────
  const [step, setStep] = useState<Step>("find");
  const [result, setResult] = useState<TrialScanResult | null>(null);
  const [error, setError] = useState("");
  const [isRestored, setIsRestored] = useState(false);
  // 복원 배너: null=확인 전, true=복원 가능, false=복원 배너 닫힘/불필요
  const [restoreBanner, setRestoreBanner] = useState<null | "available" | "hidden">(null);
  const [scanStep, setScanStep] = useState(0);
  const [cooldownMs, setCooldownMs] = useState(0);
  const [selectedCategory, setSelectedCategory] = useState("");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [businessType, setBusinessType] = useState<BusinessType>("location_based");
  const [form, setForm] = useState<TrialFormState>({
    business_name: "",
    region: "",
    extra_keyword: "",
    email: "",
    is_smart_place: undefined,
    is_franchise: false,
  });
  const [hasFaq, setHasFaq] = useState<boolean | undefined>(undefined);
  const [hasRecentPost, setHasRecentPost] = useState<boolean | undefined>(undefined);
  const [hasIntro, setHasIntro] = useState<boolean | undefined>(undefined);
  const [reviewText, setReviewText] = useState("");
  const [description, setDescription] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [isStartupMode, setIsStartupMode] = useState(false);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [primaryKeyword, setPrimaryKeyword] = useState("");

  // ── 검색 후보 state ─────────────────────────────────────────────────
  const [candidates, setCandidates] = useState<TrialBusinessCandidate[]>([]);
  const [selectedCandidateKey, setSelectedCandidateKey] = useState<string | null>(
    null,
  );
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState("");

  // ── 인라인 스마트플레이스 검색 state ──────────────────────────────────
  const [inlineSearchResults, setInlineSearchResults] = useState<TrialBusinessCandidate[]>([]);
  const [inlineSearchLoading, setInlineSearchLoading] = useState(false);
  // 검색이 끝났는데 후보가 0건인 경우를 "아직 검색 전"과 구분하기 위한 플래그
  const [inlineSearchDone, setInlineSearchDone] = useState(false);
  const [inlineSelectedCandidate, setInlineSelectedCandidate] = useState<TrialBusinessCandidate | null>(null);
  const [forceManualEntry, setForceManualEntry] = useState(false);
  // 내 가게 네이버 지도 주소(선택) — 붙여넣기로 place_id 확보 → 스마트플레이스 자동 진단
  const [placeUrl, setPlaceUrl] = useState("");
  const pastedPlaceId = (() => {
    const r = parseNaverPlaceUrl(placeUrl);
    return r.status === "ok" ? r.placeId : "";
  })();

  // ── "가게 이름만 입력" 빠른 경로(find → confirm) state ──────────────────
  const [findQuery, setFindQuery] = useState("");
  // 가게 찾기 단계에서 사용자가 따로 입력한 동네·가게 이름(수동 입력 경로에서 가게 이름에 동네가 섞이지 않게)
  const [findParts, setFindParts] = useState({ area: "", name: "" });
  // 링크(랜딩 히어로)로 받은 동네 — 수동 입력으로 넘어갈 때 지우지 않는다. 앞서 고른 다른 가게의 동네 제안값은 계속 지운다.
  const urlNeighborhoodRef = useRef("");
  const [findResults, setFindResults] = useState<TrialBusinessCandidate[]>([]);
  const [findLoading, setFindLoading] = useState(false);
  const [findDone, setFindDone] = useState(false);
  const [confirmCandidate, setConfirmCandidate] = useState<TrialBusinessCandidate | null>(null);
  // 동네·역 이름(선택) — 주소에서 찾은 제안값을 기본으로 채우고 사장님이 고친다. ChatGPT에 구 이름과 별도로 이 이름으로도 묻는다.
  const [neighborhood, setNeighborhood] = useState("");
  const [neighborhoodAuto, setNeighborhoodAuto] = useState("");
  // 업종 자동 판정이 "기타"로 떨어졌을 땐 사용자가 직접 고르기 전까지 시작 불가
  const [categoryConfirmed, setCategoryConfirmed] = useState(true);
  // 진단 실패 시 어느 경로로 돌아갈지(빠른 경로면 confirm, 직접 입력이면 info)
  const [fastPath, setFastPath] = useState(false);

  const [apiBenchmark, setApiBenchmark] = useState<{
    count: number;
    avg_score: number;
    top10_score: number;
    fallback?: string;
  } | null>(null);

  // ── 헬퍼 ────────────────────────────────────────────────────────────
  const getCandidateKey = (c: TrialBusinessCandidate): string => {
    const id = (c.naver_place_id || "").trim();
    if (id) return `id:${id}`;
    return `fb:${c.title}|${c.address || ""}|${c.mapx || ""},${c.mapy || ""}`;
  };

  const toggleTag = (tag: string) => {
    setSelectedTags((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag],
    );
  };

  // tags → info 이동 시 primaryKeyword 자동 설정
  const handleMoveToInfo = () => {
    setPrimaryKeyword((prev) => prev || selectedTags[0] || "");
    setStep("info");
  };

  const buildKeyword = () => {
    const tags = selectedTags.slice(0, 3).join(" ");
    return form.extra_keyword
      ? `${tags} ${form.extra_keyword}`.trim()
      : tags;
  };

  const saveTrialData = () => {
    try {
      localStorage.setItem(
        "aeolab_trial_prefill",
        JSON.stringify({
          name: form.business_name,
          category: selectedCategory,
          region: form.region,
          is_franchise: form.is_franchise,
        }),
      );
    } catch {
      // localStorage 접근 실패 시 무시
    }
  };

  // ── URL params 초기화 (industry, category, region, naver_place_id 모두 받음) ──
  useEffect(() => {
    const paramCategory = searchParams.get("category") || searchParams.get("industry");
    const paramName = searchParams.get("business_name");
    const paramRegion = searchParams.get("region");
    const paramPlaceId = searchParams.get("naver_place_id");
    // 랜딩 히어로에서 입력한 동네 — 동네·역 이름(ChatGPT에 구 이름과 별도로 묻는 값)으로 쓴다.
    // 플레이스 ID가 없는 후보(지역검색 결과에는 ID가 없는 경우가 흔하다)도 아래 어느 분기로든 받아야 한다.
    const paramNeighborhood = searchParams.get("neighborhood");
    if (paramNeighborhood) {
      urlNeighborhoodRef.current = paramNeighborhood.trim().slice(0, 20);
      setNeighborhood(urlNeighborhoodRef.current);
    }

    // 첫 화면에서 가게를 골라 온 경우: 여기서 고른 것과 같은 확인 화면으로 바로 간다
    const handoff = paramName ? loadHandoffCandidate<TrialBusinessCandidate>(paramName) : null;
    if (handoff) {
      setForm((prev) => ({ ...prev, region: paramRegion || prev.region }));
      // 동네 이름은 주소에서 찾은 값, 없으면 첫 화면에 입력한 값(지역 이름에 이미 들어 있으면 생략)
      const typed = urlNeighborhoodRef.current;
      const region = shortRegionFromAddress(handoff.address) || paramRegion || "";
      applyCandidate(handoff, typed && !region.includes(typed) ? typed : "");
      trackTrialInput("trial/prefilled");
      return;
    }

    // naver_place_id 있으면: 이름/지역 채우고 info 단계로 바로 이동
    if (paramPlaceId && paramName) {
      const effectiveCategory = paramCategory || "restaurant"; // 기본값
      setForm((prev) => ({
        ...prev,
        business_name: paramName,
        ...(paramRegion ? { region: paramRegion } : {}),
      }));
      setSelectedCategory(effectiveCategory);
      // "서비스(태그)" 단계를 건너뛰므로 primaryKeyword가 비어 있으면 분석 기준
      // 키워드 입력창이 placeholder만 채워진 채(실제 값은 빈 문자열) 제출 검증에
      // 걸린다 — 업종 한글명으로 최소 기본값을 채워둔다 (2026-07-20 발견 버그 수정).
      setPrimaryKeyword(FLAT_CATEGORY_MAP[effectiveCategory]?.label || effectiveCategory);
      setStep("info");
      trackTrialInput("trial/prefilled");
      return;
    }

    if (paramCategory) {
      setSelectedCategory(paramCategory);
      if (paramName) {
        setForm((prev) => ({
          ...prev,
          business_name: paramName,
          ...(paramRegion ? { region: paramRegion } : {}),
        }));
        setPrimaryKeyword(FLAT_CATEGORY_MAP[paramCategory]?.label || paramCategory);
        setStep("info");
        trackTrialInput("trial/prefilled");
      } else {
        setStep("tags");
      }
    } else if (paramName) {
      setForm((prev) => ({
        ...prev,
        business_name: paramName,
        ...(paramRegion ? { region: paramRegion } : {}),
      }));
      // 이름만 넘어온 링크 — 빠른 경로 검색창에 미리 채워 바로 후보가 뜨게 한다
      setFindQuery(paramRegion ? `${paramRegion} ${paramName}` : paramName);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── 쿨다운·세션 초기화 + 캐시 복원 감지 ────────────────────────────
  useEffect(() => {
    setCooldownMs(getTrialCooldownRemaining());
    getSafeSession().then((session) => {
      setIsLoggedIn(!!session);
    });
    // sessionStorage 캐시 확인 — URL 파라미터 없으면 자동 복원
    const paramCategory = searchParams.get("category") || searchParams.get("industry");
    const paramPlaceId = searchParams.get("naver_place_id");
    if (!paramCategory && !paramPlaceId) {
      const cached = loadResultCache();
      if (cached) {
        setResult(cached.result);
        setSelectedCategory(cached.selectedCategory);
        setSelectedTags(cached.selectedTags);
        setForm(cached.form);
        setBusinessType(cached.businessType);
        setHasFaq(cached.hasFaq);
        setHasRecentPost(cached.postAnswered ? cached.hasRecentPost : undefined);
        setHasIntro(cached.introAnswered ? cached.hasIntro : undefined);
        setIsRestored(true);
        setRestoreBanner("hidden");
        setStep("result");
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── 벤치마크 API 호출 ───────────────────────────────────────────────
  useEffect(() => {
    if (!result) return;
    const cat = selectedCategory;
    if (!cat) return;
    const reg = form.region || "전국";
    fetch(
      `${BACKEND_URL}/api/report/benchmark/${encodeURIComponent(cat)}/${encodeURIComponent(reg)}`,
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.avg_score) setApiBenchmark(d);
        else setApiBenchmark(null);
      })
      .catch(() => { setApiBenchmark(null); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result]);

  // ── 가게 이름 검색 (find 단계, 디바운스) ───────────────────────────────
  useEffect(() => {
    if (step !== "find") return;
    const q = findQuery.trim();
    if (q.length < 2) {
      setFindResults([]);
      setFindLoading(false);
      setFindDone(false);
      return;
    }
    setFindDone(false);
    let cancelled = false;
    const timer = setTimeout(async () => {
      setFindLoading(true);
      try {
        const data = await searchTrialBusiness(q);
        if (!cancelled) {
          setFindResults((data.results || []).slice(0, 5));
          // 동네만 입력한 중간 검색은 세지 않는다
          if (findParts.name || !findParts.area) {
            trackTrialInput((data.results || []).length ? "trial/results" : "trial/empty");
          }
        }
      } catch {
        if (!cancelled) {
          setFindResults([]);
          trackTrialInput("trial/error");
        }
      } finally {
        if (!cancelled) {
          setFindLoading(false);
          setFindDone(true);
        }
      }
    }, 600);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [findQuery, step]);

  // ── 쿨다운 인터벌 ───────────────────────────────────────────────────
  useEffect(() => {
    if (cooldownMs <= 0) return;
    const id = setInterval(() => {
      const remaining = getTrialCooldownRemaining();
      setCooldownMs(remaining);
      if (remaining <= 0) clearInterval(id);
    }, 60_000);
    return () => clearInterval(id);
  }, [cooldownMs]);

  // ── 인라인 SmartPlace 검색 (가게명 입력 디바운스) ──────────────────────
  useEffect(() => {
    if (step !== "info" || businessType !== "location_based" || isStartupMode) {
      setInlineSearchResults([]);
      setInlineSearchLoading(false);
      setInlineSearchDone(false);
      return;
    }
    const name = form.business_name.trim();
    if (name.length < 2) {
      setInlineSearchResults([]);
      setInlineSearchLoading(false);
      setInlineSearchDone(false);
      return;
    }
    if (inlineSelectedCandidate && inlineSelectedCandidate.title === name) return;
    setInlineSelectedCandidate(null);
    setInlineSearchDone(false);
    const timer = setTimeout(async () => {
      setInlineSearchLoading(true);
      try {
        const data = await searchTrialBusiness(name, form.region || undefined);
        setInlineSearchResults((data.results || []).slice(0, 4));
      } catch {
        setInlineSearchResults([]);
      } finally {
        setInlineSearchLoading(false);
        setInlineSearchDone(true);
      }
    }, 700);
    return () => clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.business_name, step, businessType, isStartupMode]);

  const handleInlinePlaceSelect = (candidate: TrialBusinessCandidate) => {
    setInlineSelectedCandidate(candidate);
    const addrParts = (candidate.address || "").split(" ");
    const autoRegion = addrParts.slice(0, 2).join(" ");

    // 네이버 카테고리 자동 매핑
    const mappedCategory = mapNaverCategory(candidate.category);

    setForm((prev) => ({
      ...prev,
      business_name: candidate.title,
      is_smart_place: true,
      ...(!prev.region?.trim() && autoRegion ? { region: autoRegion } : {}),
    }));

    // 유효한 카테고리면 자동 세팅 (other는 사용자가 직접 선택하도록 유지)
    if (mappedCategory && mappedCategory !== "other") {
      setSelectedCategory(mappedCategory);
    }

    setHasIntro(undefined);
    setHasRecentPost(undefined);
    setHasFaq(undefined);
    setInlineSearchResults([]);
  };

  const handleInlinePlaceClear = () => {
    setInlineSelectedCandidate(null);
    setInlineSearchResults([]);
    setForm((prev) => ({ ...prev, is_smart_place: undefined }));
    setHasIntro(undefined);
    setHasRecentPost(undefined);
    setHasFaq(undefined);
  };

  // ── 검색 핸들러 ─────────────────────────────────────────────────────
  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const remaining = getTrialCooldownRemaining();
    if (remaining > 0) {
      setCooldownMs(remaining);
      setError(
        `오늘 무료 체험을 이미 사용하셨습니다. ${formatCooldown(remaining)} 후 다시 이용하거나 회원가입 후 전체 분석을 이용하세요.`,
      );
      return;
    }
    setError("");

    const skipSearch =
      isStartupMode ||
      businessType !== "location_based" ||
      forceManualEntry ||
      !form.business_name.trim() ||
      !!inlineSelectedCandidate ||
      !!pastedPlaceId;

    if (skipSearch) {
      if (inlineSelectedCandidate) {
        const realId = (inlineSelectedCandidate.naver_place_id || "").trim();
        await runScan(realId || pastedPlaceId || null, inlineSelectedCandidate.title, inlineSelectedCandidate);
      } else {
        await runScan(pastedPlaceId || null);
      }
      return;
    }

    setSearchLoading(true);
    setSearchError("");
    setCandidates([]);
    setSelectedCandidateKey(null);
    try {
      const data = await searchTrialBusiness(
        form.business_name.trim(),
        form.region || undefined,
      );
      setCandidates(data.results || []);
      setStep("search");
    } catch {
      setSearchError(
        "네이버 검색 결과를 불러오지 못했습니다. 입력하신 정보로 바로 진단할 수 있습니다.",
      );
      setStep("search");
    } finally {
      setSearchLoading(false);
    }
  };

  const handlePlaceSelect = async (candidate: TrialBusinessCandidate) => {
    const realId = (candidate.naver_place_id || "").trim();
    setSelectedCandidateKey(getCandidateKey(candidate));
    setForm((prev) => ({ ...prev, business_name: candidate.title }));
    await runScan(realId || null, candidate.title, candidate);
  };

  const handleSkipPlaceMatch = async () => {
    await runScan(pastedPlaceId || null);
  };

  // ── 빠른 경로 핸들러 ────────────────────────────────────────────────
  const handleFindSelect = (c: TrialBusinessCandidate) => {
    trackTrialInput("trial/selected");
    applyCandidate(c);
  };

  /** 고른 가게로 업종·지역·검색어를 채우고 확인 화면을 연다. */
  const applyCandidate = (c: TrialBusinessCandidate, fallbackNeighborhood = "") => {
    const mapped = mapNaverCategory(c.category);
    const label = FLAT_CATEGORY_MAP[mapped]?.label || "";
    const kw = keywordFromNaverCategory(c.category, mapped === "other" ? "" : label);
    setSelectedCategory(mapped);
    setCategoryConfirmed(mapped !== "other");
    setPrimaryKeyword(kw);
    setSelectedTags(kw ? [kw] : []);
    setBusinessType("location_based");
    setIsStartupMode(false);
    setForceManualEntry(false);
    setForm((prev) => ({
      ...prev,
      business_name: c.title,
      region: shortRegionFromAddress(c.address) || prev.region,
      is_smart_place: true,
    }));
    setHasIntro(undefined);
    setHasRecentPost(undefined);
    setHasFaq(undefined);
    const suggested = neighborhoodSuggestion(c.title, c.address, c.jibun_address);
    setNeighborhood(suggested || fallbackNeighborhood);
    setNeighborhoodAuto(suggested);
    setConfirmCandidate(c);
    setFastPath(true);
    setError("");
    setStep("confirm");
    if (typeof window !== "undefined") window.scrollTo({ top: 0 });
  };

  const handleManual = (kind: ManualKind) => {
    trackTrialInput("trial/manual");
    setFastPath(false);
    setConfirmCandidate(null);
    setNeighborhood(findParts.area || urlNeighborhoodRef.current);
    setNeighborhoodAuto("");
    if (kind === "online") setBusinessType("non_location");
    if (kind === "startup") setIsStartupMode(true);
    else if (findParts.name || findQuery.trim()) {
      setForm((prev) => ({ ...prev, business_name: findParts.name || findQuery.trim() }));
    }
    setStep("category");
    if (typeof window !== "undefined") window.scrollTo({ top: 0 });
  };

  const handleCategoryChange = (v: string) => {
    setSelectedCategory(v);
    setCategoryConfirmed(!!v);
  };

  const handleKeywordChange = (v: string) => {
    setPrimaryKeyword(v);
    const t = v.trim();
    setSelectedTags(t ? [t] : []);
  };

  const handleConfirmStart = async () => {
    const remaining = getTrialCooldownRemaining();
    if (remaining > 0) {
      setCooldownMs(remaining);
      return;
    }
    if (!confirmCandidate) return;
    const realId = (confirmCandidate.naver_place_id || "").trim();
    await runScan(realId || pastedPlaceId || null, confirmCandidate.title, confirmCandidate);
  };

  const runScan = async (
    naverPlaceId: string | null,
    candidateTitle?: string,
    selectedCandidate?: TrialBusinessCandidate,
  ) => {
    setError("");
    setStep("scanning");
    setRestoreBanner("hidden");
    setScanStep(0);
    // 시작 버튼이 화면 아래쪽에 있어 스크롤이 내려간 채 진행 화면이 열리는 문제 방지
    if (typeof window !== "undefined") window.scrollTo({ top: 0 });

    const stepInterval = setInterval(() => {
      setScanStep((prev) => {
        if (prev < SCAN_STEPS_LOCATION.length - 1) return prev + 1;
        clearInterval(stepInterval);
        return prev;
      });
    }, 4000);

    try {
      const keyword = buildKeyword();
      const businessNameOverride = candidateTitle || form.business_name;
      // 측정 요청을 실제로 보내는 시점(2026-11-28 이전에는 이 계측을 부르는 곳이 없었다)
      trackTrialStart(selectedCategory);
      const data = await trialScan({
        business_name:
          isStartupMode && !businessNameOverride
            ? `[${selectedCategory}] 예비창업`
            : businessNameOverride,
        category: selectedCategory,
        region: form.region || undefined,
        keyword: keyword || undefined,
        keywords: (() => {
          const effectiveKeywords = primaryKeyword
            ? [primaryKeyword, ...selectedTags.filter(t => t !== primaryKeyword)]
            : selectedTags;
          return effectiveKeywords.length > 0 ? effectiveKeywords : undefined;
        })(),
        email: form.email || undefined,
        business_type: businessType,
        has_faq: hasFaq ?? false,
        has_recent_post: hasRecentPost ?? false,
        has_intro: hasIntro ?? false,
        is_smart_place: form.is_smart_place,
        is_franchise: form.is_franchise,
        review_text: reviewText || undefined,
        description: description || undefined,
        naver_place_id: naverPlaceId || undefined,
        // 동네·역 이름은 위치 기반 업종에서만 보낸다(빠른 경로 확인 화면·직접 입력 화면 공통)
        neighborhood: businessType !== "non_location" && !isStartupMode && neighborhood.trim() ? neighborhood.trim() : undefined,
        place_match: selectedCandidate
          ? {
              title: selectedCandidate.title,
              address: selectedCandidate.address,
              phone: selectedCandidate.phone,
              naver_place_id: selectedCandidate.naver_place_id,
              naver_place_url: selectedCandidate.naver_place_url,
              category: selectedCandidate.category,
              mapx: selectedCandidate.mapx,
              mapy: selectedCandidate.mapy,
            }
          : undefined,
      });
      clearInterval(stepInterval);
      setScanStep(SCAN_STEPS_LOCATION.length - 1);
      recordTrialUse();
      setResult(data);
      setIsRestored(false);
      // sessionStorage + localStorage 양쪽에 결과 캐시 저장 (탭 닫아도 1시간 내 복원)
      saveResultCache({
        result: data,
        selectedCategory,
        selectedTags,
        form,
        businessType,
        hasFaq: hasFaq ?? false,
        hasRecentPost: hasRecentPost ?? false,
        hasIntro: hasIntro ?? false,
        introAnswered: hasIntro !== undefined,
        postAnswered: hasRecentPost !== undefined,
      });
      setStep("result");
      if (typeof window !== "undefined") window.scrollTo({ top: 0 });
    } catch (err: unknown) {
      clearInterval(stepInterval);
      trackTrialInput(err instanceof ApiError && err.code === "TRIAL_LIMIT" ? "trial/scan_limit" : "trial/scan_error");
      if (err instanceof ApiError && err.code === "TRIAL_LIMIT") {
        setError(
          "하루 무료 체험 한도(3회)에 도달했습니다. 내일 다시 시도하거나 회원가입 후 전체 분석을 이용하세요.",
        );
        recordTrialUse();
        setCooldownMs(TRIAL_DAY_MS);
      } else {
        setError("측정 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.");
      }
      setStep(fastPath ? "confirm" : "info");
    }
  };

  const reset = () => {
    clearResultCache();
    setIsRestored(false);
    setRestoreBanner("hidden");
    setStep("find");
    setFindQuery("");
    setFindParts({ area: "", name: "" });
    setFindResults([]);
    setFindLoading(false);
    setFindDone(false);
    setConfirmCandidate(null);
    setNeighborhood("");
    setNeighborhoodAuto("");
    setCategoryConfirmed(true);
    setFastPath(false);
    setIsStartupMode(false);
    setPlaceUrl("");
    setResult(null);
    setSelectedCategory("");
    setSelectedTags([]);
    setBusinessType("location_based");
    setForm({
      business_name: "",
      region: "",
      extra_keyword: "",
      email: "",
      is_smart_place: undefined,
      is_franchise: false,
    });
    setScanStep(0);
    setCandidates([]);
    setSearchLoading(false);
    setSearchError("");
    setForceManualEntry(false);
    setInlineSearchResults([]);
    setInlineSearchLoading(false);
    setInlineSearchDone(false);
    setInlineSelectedCandidate(null);
  };

  // 캐시에서 결과 복원
  const restoreFromCache = () => {
    const cached = loadResultCache();
    if (!cached) return;
    setResult(cached.result);
    setSelectedCategory(cached.selectedCategory);
    setSelectedTags(cached.selectedTags);
    setForm(cached.form);
    setBusinessType(cached.businessType);
    setHasFaq(cached.hasFaq);
    setHasRecentPost(cached.postAnswered ? cached.hasRecentPost : undefined);
    setHasIntro(cached.introAnswered ? cached.hasIntro : undefined);
    setIsRestored(true);
    setRestoreBanner("hidden");
    setStep("result");
  };

  // ── 렌더 ────────────────────────────────────────────────────────────
  return (
    <main className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-100 px-4 py-4">
        <div className="max-w-5xl mx-auto flex items-center justify-between">
          <Link href="/" className="text-xl font-bold text-blue-600">
            AEOlab
          </Link>
          <div className="flex items-center gap-2 md:gap-3">
            <span className="text-sm text-gray-600">무료 AI 노출 진단</span>
            <AuthNavControlClient />
          </div>
        </div>
      </header>

      {/* 이전 결과 복원 배너 */}
      {restoreBanner === "available" && (
        <div className="bg-amber-50 border-b border-amber-200 px-4 py-3">
          <div className="max-w-5xl mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
            <p className="text-sm text-amber-900 font-medium">
              이전 측정 결과가 저장되어 있습니다. 이어서 보시겠어요?
            </p>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={restoreFromCache}
                className="text-sm font-semibold text-amber-900 bg-amber-100 border border-amber-300 rounded-lg px-3 py-1.5 hover:bg-amber-200 transition-colors"
              >
                이전 결과 보기
              </button>
              <button
                onClick={() => {
                  clearResultCache();
                  setRestoreBanner("hidden");
                }}
                className="text-sm text-amber-700 hover:text-amber-900 px-2 py-1.5 transition-colors"
              >
                새로 측정
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 입력 단계 (category / tags / info / search) */}
      {(step === "find" || step === "confirm") && (
        <TrialFindStep
          step={step}
          query={findQuery}
          setQuery={setFindQuery}
          onParts={(parts) => {
            setFindParts(parts);
            if (parts.name) trackTrialInput("trial/typed");
          }}
          results={findResults}
          loading={findLoading}
          done={findDone}
          onSelect={handleFindSelect}
          onManual={handleManual}
          candidate={confirmCandidate}
          form={form}
          setForm={setForm}
          selectedCategory={selectedCategory}
          categoryConfirmed={categoryConfirmed}
          onCategoryChange={handleCategoryChange}
          primaryKeyword={primaryKeyword}
          onKeywordChange={handleKeywordChange}
          neighborhood={neighborhood}
          setNeighborhood={setNeighborhood}
          neighborhoodAuto={neighborhoodAuto}
          hasFaq={hasFaq}
          setHasFaq={setHasFaq}
          hasRecentPost={hasRecentPost}
          setHasRecentPost={setHasRecentPost}
          hasIntro={hasIntro}
          setHasIntro={setHasIntro}
          placeUrl={placeUrl}
          setPlaceUrl={setPlaceUrl}
          cooldownMs={cooldownMs}
          error={error}
          onBack={() => setStep("find")}
          onStart={handleConfirmStart}
        />
      )}

      {step !== "result" && step !== "scanning" && step !== "find" && step !== "confirm" && (
        <TrialInputStep
          step={step}
          setStep={setStep}
          selectedCategory={selectedCategory}
          setSelectedCategory={setSelectedCategory}
          selectedTags={selectedTags}
          setSelectedTags={setSelectedTags}
          toggleTag={toggleTag}
          businessType={businessType}
          setBusinessType={setBusinessType}
          form={form}
          setForm={setForm}
          hasFaq={hasFaq}
          setHasFaq={setHasFaq}
          hasRecentPost={hasRecentPost}
          setHasRecentPost={setHasRecentPost}
          hasIntro={hasIntro}
          setHasIntro={setHasIntro}
          reviewText={reviewText}
          setReviewText={setReviewText}
          description={description}
          setDescription={setDescription}
          showAdvanced={showAdvanced}
          setShowAdvanced={setShowAdvanced}
          isStartupMode={isStartupMode}
          setIsStartupMode={setIsStartupMode}
          candidates={candidates}
          searchLoading={searchLoading}
          searchError={searchError}
          selectedCandidateKey={selectedCandidateKey}
          forceManualEntry={forceManualEntry}
          cooldownMs={cooldownMs}
          error={error}
          onSearch={handleSearch}
          onPlaceSelect={handlePlaceSelect}
          onSkipPlaceMatch={handleSkipPlaceMatch}
          getCandidateKey={getCandidateKey}
          primaryKeyword={primaryKeyword}
          setPrimaryKeyword={setPrimaryKeyword}
          neighborhood={neighborhood}
          setNeighborhood={setNeighborhood}
          onMoveToInfo={handleMoveToInfo}
          inlineSearchResults={inlineSearchResults}
          inlineSearchLoading={inlineSearchLoading}
          inlineSearchDone={inlineSearchDone}
          inlineSelectedCandidate={inlineSelectedCandidate}
          onInlinePlaceSelect={handleInlinePlaceSelect}
          onInlinePlaceClear={handleInlinePlaceClear}
          placeUrl={placeUrl}
          setPlaceUrl={setPlaceUrl}
        />
      )}

      {/* 스캐닝 단계 */}
      {step === "scanning" && (
        <div className="max-w-2xl mx-auto px-4 py-10">
          <TrialScanningStep
            scanStep={scanStep}
            scanSteps={businessType === "non_location" ? SCAN_STEPS_NON_LOCATION : SCAN_STEPS_LOCATION}
            selectedTag={selectedTags[0] ?? ""}
            region={form.region}
            briefingCategory={getBriefingEligibility(selectedCategory, false, briefingCats?.active, briefingCats?.likely)}
          />
        </div>
      )}

      {/* 결과 단계 */}
      {step === "result" && result && (
        <TrialResultStep
          result={result}
          selectedCategory={selectedCategory}
          selectedTags={selectedTags}
          form={form}
          businessType={businessType}
          hasFaq={hasFaq ?? false}
          hasRecentPost={hasRecentPost ?? false}
          hasIntro={hasIntro ?? false}
          introAnswered={hasIntro !== undefined}
          postAnswered={hasRecentPost !== undefined}
          isLoggedIn={isLoggedIn}
          apiBenchmark={apiBenchmark}
          onSaveTrialData={saveTrialData}
          onReset={reset}
          isRestored={isRestored}
          onRescan={reset}
        />
      )}
      <SiteFooter />
    </main>
  );
}
