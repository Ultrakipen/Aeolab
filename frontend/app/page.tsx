import { GEMINI_MEASUREMENT_LIVE as GEMINI_LIVE } from "@/lib/featureFlags";
import Link from "next/link";
import {
  Check, Lock, CreditCard, Clock, Search, Bot, MessageCircle, Camera, X, CheckCircle2, TrendingUp,
  Sparkles, MapPin, Ban, FileText, MousePointerClick, Globe, Building2, ClipboardList, BarChart3,
  Trophy, ListChecks, PenLine, Newspaper, MessageSquareText, KeyRound, Bell, ShieldCheck,
  ArrowRight, Utensils, Coffee, Croissant, Beer, BedDouble,
} from "lucide-react";
import HeroSection from "@/components/landing/HeroSection";
import ChatGPTCompareSection from "@/components/landing/ChatGPTCompareSection";
import AEOCompareSection from "@/components/landing/AEOCompareSection";
import DashboardPreview from "@/components/landing/DashboardPreview";
import TrackedCTA from "@/components/analytics/TrackedCTA";
import PricingAnchorTracker from "@/components/analytics/PricingAnchorTracker";
import FAQSection from "@/components/landing/FAQSection";
import Testimonials from "@/components/landing/Testimonials";
import AgencyServiceSection from "@/components/landing/AgencyServiceSection";
import InlineKeywordWidget from "@/components/landing/InlineKeywordWidget";
import { HowAeolabIntegrated } from "@/components/landing/HowAeolabIntegrated";
import { MobileAccordion } from "@/components/landing/MobileAccordion";
import { LandingHeaderNav } from "./LandingHeaderNav";
import { SiteFooter } from "@/components/common/SiteFooter";
import LandingScrollAnimation from "@/components/landing/LandingScrollAnimation";
import ScrollDepthTracker from "@/components/analytics/ScrollDepthTracker";
import SectionViewTracker from "@/components/analytics/SectionViewTracker";
import HeaderHelpSearch from "@/components/landing/HeaderHelpSearch";
import HelpFAQFloat from "@/components/landing/HelpFAQFloat";
import { PLAN_PRICES, PLANS, FIRST_MONTH_DISCOUNT_PRICES } from "@/lib/plans";

const FLOAT_SHADOW = "var(--aeo-shadow-float)";

// 2026-11-08: "광고비 30% 대체 시 연 N만원 절감" 계산은 근거 없는 가정이라 제거(광고비 점검 문구로 대체)

export default function LandingPage() {

  return (
    <main className="min-h-screen" style={{ background: "#FFFFFF" }}>
      {/* 반복 영역 건너뛰기(WCAG 2.4.1·KWCAG) — 키보드 사용자가 헤더 메뉴 8개를 지나치지 않고 본문으로 이동 */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:px-4 focus:py-2.5 focus:rounded-lg focus:bg-white focus:text-blue-700 focus:font-bold focus:text-sm focus:shadow-lg focus:ring-2 focus:ring-blue-600"
      >
        본문 바로가기
      </a>
      <LandingScrollAnimation />
      <ScrollDepthTracker />
      <SectionViewTracker />

      {/* ── 헤더 ── */}
      <header
        className="sticky top-0 z-50 border-b backdrop-blur-md"
        style={{
          background: "rgba(255,255,255,0.95)",
          borderColor: "#E2E8F0",
          height: "64px",
        }}
      >
        <div className="max-w-[1020px] mx-auto px-4 md:px-7 h-full flex items-center justify-between">
          {/* 로고 */}
          <div className="flex items-center gap-1 shrink-0">
            <span
              className="text-lg font-black"
              style={{ color: "#0F172A", fontFamily: "var(--font-pretendard,'Pretendard Variable',sans-serif)", letterSpacing: "-0.8px" }}
            >
              AEO
            </span>
            <span
              className="text-lg font-black"
              style={{ color: "#2563EB", fontFamily: "var(--font-pretendard,'Pretendard Variable',sans-serif)" }}
            >
              lab
            </span>
            <span
              className="hidden sm:flex items-center text-sm ml-2 px-2 py-0.5 rounded-full font-medium whitespace-nowrap"
              style={{ color: "#2563EB", background: "#EFF6FF", border: "1px solid #BFDBFE" }}
            >
              AI 노출 관리
            </span>
          </div>

          {/* 네비게이션 */}
          <nav className="flex items-center gap-0.5 shrink-0">
            <Link
              href="/how-it-works"
              className="hidden lg:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              서비스 안내
            </Link>
            <Link
              href="/area"
              className="hidden xl:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              우리 동네 상권
            </Link>
            <Link
              href="/tools"
              className="hidden xl:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              사장님 계산기
            </Link>
            <Link
              href="/pricing"
              className="hidden md:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              요금제
            </Link>
            <Link
              href="/faq"
              className="hidden md:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              FAQ
            </Link>
            <Link
              href="/board"
              className="hidden lg:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              문의
            </Link>
            <Link
              href="/showcase"
              className="hidden md:inline-block text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors hover:bg-slate-50 whitespace-nowrap"
              style={{ color: "#475569" }}
            >
              실사용 화면
            </Link>
            {/* PC 전용 도움말 검색창 — lg:flex (lg 미만에서 숨김) */}
            <div className="hidden lg:flex items-center ml-2">
              <HeaderHelpSearch />
            </div>
            <LandingHeaderNav />
          </nav>
        </div>
      </header>

      {/* ── 1. HERO ── */}
      <HeroSection />

      {/* ── 1-B. 3중 효과 배너 — Hero 직후 ── */}
      <div className="bg-blue-50 border-b border-blue-100 py-3 px-4">
        <div className="max-w-[1020px] mx-auto flex flex-col sm:flex-row sm:flex-wrap items-center justify-center gap-1.5 sm:gap-6 text-sm text-gray-700 text-center">
          <span className="font-semibold text-gray-800 whitespace-nowrap">스마트플레이스·블로그 개선 방법을 알면</span>
          <span className="hidden sm:block text-gray-600">→</span>
          <span className="whitespace-nowrap inline-flex items-center gap-1.5"><Search className="w-4 h-4 text-blue-600" aria-hidden="true" /><strong className="text-blue-700">네이버 검색 상위노출</strong> 가능성 ↑</span>
          <span className="hidden sm:block text-gray-600">·</span>
          <span className="whitespace-nowrap inline-flex items-center gap-1.5"><Bot className="w-4 h-4 text-purple-600" aria-hidden="true" /><strong className="text-purple-700">AI 브리핑·AI탭</strong> 노출 가능성 ↑</span>
          <span className="hidden sm:block text-gray-600">·</span>
          <span className="sm:whitespace-nowrap inline-flex items-center gap-1.5"><MessageCircle className="w-4 h-4 text-green-700" aria-hidden="true" /><strong className="text-green-700">{GEMINI_LIVE ? "ChatGPT·Gemini·Google AI" : "ChatGPT·Google AI"}</strong> 노출 현황 측정·추적</span>
          <span className="hidden sm:block text-gray-600">·</span>
          <Link href="/showcase" className="whitespace-nowrap font-semibold text-blue-600 hover:underline inline-flex items-center gap-1.5 min-h-[44px]">
            <Camera className="w-4 h-4" aria-hidden="true" /> 실제 구독 사업장 화면 보기 <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {/* ── 2. WHY — Before / After (#FFFFFF) ── */}
      <section className="px-4 py-3 md:py-20" style={{ background: "#FFFFFF" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="광고와 별개로, AI 답변에 나올 준비가 필요합니다 — 자세히 보기">
          <div className="text-center mb-6 md:mb-8 fade-up">
            <p className="text-sm font-bold tracking-widets mb-2" style={{ color: "#2563EB" }}>
              WHY AEOLAB
            </p>
            <p className="text-sm text-gray-600 mb-2 break-keep">
              지금 네이버 광고만 하고 있다면 — 이 차이를 확인하세요
            </p>
            <h2
              className="text-2xl md:text-3xl font-black tracking-tight break-keep"
              style={{ color: "#0F172A", letterSpacing: "-0.6px" }}
            >
              광고와 별개로,{" "}
              <span style={{
                background: "linear-gradient(90deg, #2563EB 0%, #7C3AED 100%)",
                WebkitBackgroundClip: "text",
                WebkitTextFillColor: "transparent",
                backgroundClip: "text",
              }}>AI 답변에 나올 준비가 필요합니다</span>
            </h2>
            <p className="text-sm md:text-base mt-2 break-keep max-w-xl mx-auto" style={{ color: "#475569" }}>
              네이버 광고는 비용을 쓰는 동안만 노출됩니다. AI 답변(AI 브리핑·AI탭·ChatGPT·Gemini)에는 광고와 별개로 가게 정보·리뷰·콘텐츠가 쓰입니다
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-3 md:gap-4">
            {/* Before */}
            <div
              className="card-hover slide-left fade-up bg-white rounded-xl p-5 md:p-6 border"
              style={{ borderColor: "#E2E8F0", boxShadow: FLOAT_SHADOW }}
            >
              <span
                className="inline-flex items-center text-sm font-bold px-2.5 py-0.5 rounded-full mb-3"
                style={{ background: "#FEF2F2", color: "#9F1239" }}
              >
                네이버 광고만 의존 시
              </span>
              <h3 className="text-base md:text-lg font-bold mb-0.5 break-keep" style={{ color: "#0F172A" }}>
                광고는 멈추면 노출도 멈춥니다
              </h3>
              <p className="text-sm mb-3" style={{ color: "#45556C" }}>
                비용을 쓰는 동안만 광고 영역에 노출됩니다
              </p>
              {/* 광고비 소진 SVG */}
              <svg viewBox="0 0 300 100" className="w-full h-auto">
                <line x1="0" y1="75" x2="300" y2="75" stroke="#E2E8F0" strokeWidth="1" />
                <line x1="0" y1="45" x2="300" y2="45" stroke="#E2E8F0" strokeWidth="1" strokeDasharray="3,3" />
                {/* 광고 ON 구간 — 빨간 실선 */}
                <path d="M 0,30 L 70,27 L 140,28 L 165,27" stroke="#DC2626" strokeWidth="2.5" fill="none" strokeLinecap="round" />
                {/* 광고 OFF 급락 */}
                <path d="M 165,27 L 172,75" stroke="#DC2626" strokeWidth="2.5" fill="none" strokeLinecap="round" strokeDasharray="4,4" />
                {/* OFF 이후 — 회색 바닥선 */}
                <path d="M 172,75 L 300,75" stroke="#CBD5E1" strokeWidth="2" fill="none" strokeLinecap="round" />
                {/* 광고비 충전 바 (ON 구간 시각화) */}
                <rect x="4" y="57" width="155" height="17" rx="3" fill="#FEE2E2" />
                <rect x="4" y="57" width="155" height="17" rx="3" fill="#DC2626" />
                <text x="82" y="70" textAnchor="middle" fill="#FFFFFF" fontSize="11" fontWeight="bold">광고비 소진 중</text>
                {/* OFF 수직선 */}
                <line x1="169" y1="6" x2="169" y2="77" stroke="#CBD5E1" strokeWidth="1" strokeDasharray="2,2" />
                <text x="65" y="13" textAnchor="middle" fill="#DC2626" fontSize="11">광고비 ON</text>
                <text x="232" y="92" textAnchor="middle" fill="#45556C" fontSize="11">OFF → 광고 노출 중단</text>
                <circle cx="169" cy="27" r="3.5" fill="#DC2626" />
              </svg>
              <ul className="mt-3 space-y-1 text-sm" style={{ color: "#475569" }}>
                <li className="flex items-start gap-2">
                  <X className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} style={{ color: "#DC2626" }} aria-hidden="true" />
                  매달 광고비 지출 (업종·지역·경쟁에 따라 다름)
                </li>
                <li className="flex items-start gap-2">
                  <X className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} style={{ color: "#DC2626" }} aria-hidden="true" />
                  끄는 순간 검색 결과에서 사라짐
                </li>
                <li className="flex items-start gap-2 break-keep">
                  <X className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} style={{ color: "#DC2626" }} aria-hidden="true" />
                  AI 검색(ChatGPT·Gemini·Google AI·네이버 AI탭·AI 브리핑)에 나오는지는 광고와 별개로 정해져, 광고만으로는 챙겨지지 않음
                </li>
              </ul>
            </div>

            {/* After */}
            <div
              className="card-hover slide-right fade-up rounded-xl p-5 md:p-6 text-white relative overflow-hidden"
              style={{ background: "linear-gradient(135deg, #1D4ED8 0%, #4F46E5 100%)", boxShadow: FLOAT_SHADOW }}
            >
              <div
                className="absolute inset-0 pointer-events-none"
                style={{ backgroundImage: "radial-gradient(ellipse 60% 60% at 80% 10%,rgba(255,255,255,0.12) 0%,transparent 60%)" }}
                aria-hidden="true"
              />
              <div className="relative">
                <span className="inline-flex items-center text-sm font-bold bg-black/25 text-white px-2.5 py-0.5 rounded-full mb-3">
                  AEOlab → AI가 추천하기 좋게 차근차근 정리
                </span>
                <h3 className="text-base md:text-lg font-bold mb-0.5 break-keep">
                  AI 검색에 나올 준비 상태를 점검하고, 고칠 순서를 알려드립니다
                </h3>
                <p className="text-sm mb-3" style={{ color: "rgba(255,255,255,0.92)" }}>월 17,900원 · 첫 달 8,950원 · 모든 업종</p>
                <svg viewBox="0 0 300 100" className="w-full h-auto">
                  <line x1="0" y1="75" x2="300" y2="75" stroke="rgba(255,255,255,.15)" strokeWidth="1" />
                  <path d="M 0,70 L 50,57 L 100,50 L 150,40 L 200,30 L 250,22 L 300,15 L 300,100 L 0,100 Z" fill="rgba(255,255,255,0.08)" />
                  <path d="M 0,70 L 50,57 L 100,50 L 150,40 L 200,30 L 250,22 L 300,15" stroke="white" strokeWidth="2" fill="none" strokeLinecap="round" />
                  <circle cx="100" cy="50" r="3" fill="white" />
                  <circle cx="200" cy="30" r="3" fill="white" />
                  <circle cx="300" cy="15" r="3" fill="white" />
                  <text x="150" y="12" textAnchor="middle" fill="white" fontSize="12">주간 변화 추적 화면 (예시)</text>
                </svg>
                <ul className="mt-3 space-y-1 text-sm" style={{ color: "rgba(255,255,255,0.96)" }}>
                  <li className="flex items-start gap-2">
                    <Check className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} aria-hidden="true" />
                    네이버 AI탭·AI 브리핑 노출 준비 <span className="whitespace-nowrap" style={{ color: "rgba(255,255,255,0.9)" }}>(업종별 자동 적용)</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} aria-hidden="true" />
                    {GEMINI_LIVE ? "ChatGPT·Gemini·Google AI" : "ChatGPT·Google AI"} 현황 정기 측정 — 모든 업종
                  </li>
                  <li className="flex items-start gap-2 break-keep">
                    <Check className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} aria-hidden="true" />
                    스마트플레이스·블로그 개선 → 네이버 검색 노출 가능성도 함께 높아집니다
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={3} aria-hidden="true" />
                    광고와 별개로, AI 답변에 쓰일 정보를 하나씩 정리합니다
                  </li>
                </ul>
              </div>
            </div>
          </div>
          </MobileAccordion>
        </div>
      </section>

      {/* ── 3. PROOF — 신뢰 데이터 Bento Grid (#FFFFFF 연속) ── */}
      <section className="px-4 py-12 md:py-20" style={{ background: "#FFFFFF" }}>
        <div className="max-w-[1020px] mx-auto">
          <div className="text-center mb-6 md:mb-8 fade-up">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#2563EB" }}>
              네이버 공식 발표 · AEOlab 효과가 아닌 네이버 집계
            </p>
            <h2
              className="text-2xl md:text-3xl font-black break-keep"
              style={{ color: "#0F172A", letterSpacing: "-0.6px" }}
            >
              네이버가 발표한 AI 브리핑 효과
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4">
            {/* 메인 카드 — 파랑→인디고 그라디언트 */}
            <div
              className="card-hover fade-up count-reveal delay-1 md:col-span-2 rounded-xl p-5 md:p-7 relative overflow-hidden text-white"
              style={{
                background: "linear-gradient(135deg, #1D4ED8 0%, #4F46E5 100%)",
                boxShadow: "0 8px 40px rgba(79,70,229,0.35)",
              }}
            >
              <div
                className="absolute inset-0 pointer-events-none"
                style={{ backgroundImage: "radial-gradient(ellipse 80% 60% at 90% 0%,rgba(255,255,255,0.10) 0%,transparent 60%)" }}
                aria-hidden="true"
              />
              <div className="relative">
                <p className="text-sm font-bold mb-1.5" style={{ color: "rgba(255,255,255,0.95)" }}>플레이스 AI 브리핑 적용 업체 클릭률 변화</p>
                <p className="stat-number-xl text-white mb-1.5">
                  +27.4%
                  <span className="text-sm font-bold ml-2 px-2 py-0.5 rounded-full align-middle" style={{ background: "rgba(15,23,42,0.3)", color: "#FFFFFF" }}>네이버 발표</span>
                </p>
                <p className="text-sm md:text-base break-keep mb-1" style={{ color: "rgba(255,255,255,0.96)" }}>
                  네이버 발표: 플레이스 AI 브리핑 적용 업체의 클릭률이 늘었습니다
                </p>
                <p className="text-sm font-semibold break-keep" style={{ color: "rgba(255,255,255,0.96)" }}>
                  같은 발표: 플레이스 체류시간 +10.4% · 예약·주문 +8% (AEOlab 이용 효과가 아닙니다)
                </p>
                <p className="text-sm mt-3" style={{ color: "rgba(255,255,255,0.92)" }}>
                  네이버 2025년 8월 공식 발표 · 플레이스 AI 브리핑 적용 업체 · 도입 전후 비교
                </p>
                <a
                  href="https://www.hankyung.com/article/202508212669g"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm text-white/95 underline hover:text-white mt-0.5 inline-flex items-center gap-1 min-h-[44px]"
                >
                  한국경제 보도 원문<span className="sr-only"> (새 창)</span> <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                </a>
                <p className="text-sm mt-1.5 break-keep" style={{ color: "rgba(255,255,255,0.96)" }}>
                  측정 시점·지역·업종에 따라 달라질 수 있습니다
                </p>
                <p className="text-sm mt-1.5 break-keep" style={{ color: "rgba(255,255,255,0.92)" }}>
                  ※ 가게 요약형(플레이스형) AI 브리핑 대상은 음식점·카페·베이커리·바·숙박 업종. 그 외 업종도 블로그·콘텐츠가 채택되면 글 모음형(정보형) AI 브리핑 노출이 가능하며, 네이버 AI탭·ChatGPT·Gemini로도 측정·개선합니다
                </p>
              </div>
            </div>

            {/* 보조 카드 3개 */}
            <div className="fade-up flex flex-col gap-3">
              {[
                { num: "3,000만+", label: "네이버 AI 브리핑 사용자", sub: "네이버 3분기 컨퍼런스콜 발표 (2025.11.5) · 내 가게 노출 효과가 아닌 전체 사용자 수", delay: "delay-1", isAiTab: false },
                { num: "1,000만", label: "네이버 AI탭 월간 이용자(MAU)", sub: "네이버 2026년 2분기 실적발표 자료 (2026.8.7) · 2026-06-25 정식 출시 · 내 가게 노출 효과가 아닌 전체 이용자 수", delay: "delay-2", isAiTab: false },
                { num: "59종+", label: "모든 업종 측정 가능", sub: "AI탭·글로벌 AI 기준 · 업종별 노출 경로 자동 안내", delay: "delay-3", isAiTab: true },
              ].map((item) => (
                <div
                  key={item.label}
                  className={`card-hover count-reveal ${item.delay} rounded-xl border p-3.5 flex flex-col gap-0.5`}
                  style={{
                    background: item.isAiTab ? "#F5F3FF" : "#FFFFFF",
                    borderColor: item.isAiTab ? "#A5B4FC" : "#E2E8F0",
                    boxShadow: FLOAT_SHADOW,
                  }}
                >
                  {item.isAiTab && (
                    <p className="text-sm font-bold mb-0.5" style={{ color: "#4F46E5" }}>AEOlab 측정 범위</p>
                  )}
                  <p
                    className="text-2xl md:text-3xl font-black leading-none"
                    style={{
                      color: item.isAiTab ? "#4F46E5" : "#0F172A",
                      fontFamily: "var(--font-pretendard,'Pretendard Variable',sans-serif)",
                    }}
                  >
                    {item.num}
                  </p>
                  <p className="text-sm font-semibold" style={{ color: "#1E293B" }}>{item.label}</p>
                  <p className="text-sm" style={{ color: "#45556C" }}>{item.isAiTab ? "AI탭·글로벌 AI 기준 · 업종별 노출 경로 자동 안내" : item.sub}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ── 3-B. TRUST — AEOlab 서비스 신뢰 지표 (모바일 접힘, 스크롤 길이 영향 없음) ── */}
      <div className="px-4 py-3 md:p-0">
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="AEOlab이 실제로 측정하는 것 — 신뢰 지표 보기" defaultOpen>
            <Testimonials />
          </MobileAccordion>
        </div>
      </div>

      {/* ── 1-A. AI 검색 노출 — 업종 분기 다이어그램 + 개선 방법 통합 ── */}
      <section className="px-4 py-3 md:py-16" style={{ background: "#F8FAFC", borderBottom: "1px solid #E2E8F0" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="AI 검색 노출, 업종마다 경로가 다릅니다 — 업종별 노출 경로 보기">

          {/* PART 1 — 도입 */}
          <div className="text-center mb-10">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#2563EB" }}>업종별 AI 노출 경로</p>
            <h2 className="text-2xl md:text-3xl font-black tracking-tight break-keep" style={{ color: "#0F172A", letterSpacing: "-0.6px" }}>
              AI 검색 노출, 업종마다 경로가 다릅니다
            </h2>
            <p className="mt-3 text-base md:text-lg break-keep max-w-xl mx-auto font-semibold" style={{ color: "#007a55" }}>
              하지만 출발점은 모든 업종이 같습니다 — 스마트플레이스 정비
            </p>
          </div>

          {/* PART 2 — 업종 분기 다이어그램 */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5 mb-8">

            {/* 그룹 A */}
            <div className="rounded-2xl border-2 border-emerald-200 bg-emerald-50 p-5 md:p-6">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <p className="text-base font-black text-gray-800 break-keep">음식점·카페·베이커리·바·숙박</p>
                </div>
                <span className="flex-shrink-0 ml-3 px-3 py-1 rounded-full text-sm font-bold bg-emerald-700 text-white whitespace-nowrap">가게 요약형 브리핑 대상</span>
              </div>

              <div className="space-y-3 mb-4">
                <div className="flex items-start gap-3 rounded-xl bg-white border border-emerald-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-emerald-700" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">네이버 AI 브리핑</p>
                    <p className="text-sm text-gray-600">검색 결과 상단에 자동 노출되는 AI 추천 박스</p>
                  </div>
                </div>
                <div className="flex items-start gap-3 rounded-xl bg-white border border-emerald-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-emerald-700" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">네이버 AI탭 답변</p>
                    <p className="text-sm text-gray-600">검색결과 &apos;AI&apos; 탭 클릭 시 등장하는 AI 답변</p>
                  </div>
                </div>
                <div className="flex items-start gap-3 rounded-xl bg-white border border-emerald-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-emerald-700" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">ChatGPT·Gemini·Google AI 답변</p>
                    <p className="text-sm text-gray-600">내 가게가 AI 답변에 나오는지 측정합니다 (노출 보장 아님)</p>
                    <p className="text-sm text-gray-600 mt-0.5">ChatGPT 측정은 AI 학습 데이터 기반이며 실시간 웹 검색 결과와 다를 수 있습니다</p>
                  </div>
                </div>
              </div>

            </div>

            {/* 그룹 B */}
            <div className="rounded-2xl border-2 border-blue-200 bg-blue-50 p-5 md:p-6">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <p className="text-base font-black text-gray-800 break-keep">학원·병원·법무사·부동산·쇼핑 등</p>
                </div>
                <span className="flex-shrink-0 ml-3 px-3 py-1 rounded-full text-sm font-bold bg-blue-600 text-white whitespace-nowrap">글 모음형 브리핑 · AI탭</span>
              </div>

              <div className="space-y-3 mb-4">
                <div className="flex items-start gap-3 rounded-xl bg-white border border-blue-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-blue-600" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">네이버 AI 브리핑 (글 모음형)</p>
                    <p className="text-sm text-gray-600">블로그·콘텐츠가 출처로 채택되면 지금도 노출 가능</p>
                    <p className="text-sm text-gray-600 mt-0.5 break-keep">가게 요약형은 업종을 넓혀 갈 계획이라고 네이버가 밝혔습니다(적용 현황은 네이버 공지 기준)</p>
                  </div>
                </div>
                <div className="flex items-start gap-3 rounded-xl bg-white border border-blue-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-blue-600" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">네이버 AI탭 답변</p>
                    <p className="text-sm text-gray-600">검색결과 &apos;AI&apos; 탭 클릭 시 등장하는 AI 답변</p>
                  </div>
                </div>
                <div className="flex items-start gap-3 rounded-xl bg-white border border-blue-100 px-4 py-3">
                  <CheckCircle2 className="w-5 h-5 mt-0.5 flex-shrink-0 text-blue-600" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-bold text-gray-800">ChatGPT·Gemini·Google AI 답변</p>
                    <p className="text-sm text-gray-600">내 가게가 AI 답변에 나오는지 측정합니다 (노출 보장 아님)</p>
                    <p className="text-sm text-gray-600 mt-0.5">ChatGPT 측정은 AI 학습 데이터 기반이며 실시간 웹 검색 결과와 다를 수 있습니다</p>
                  </div>
                </div>
              </div>

              <p className="text-sm text-blue-700 bg-blue-100 rounded-lg px-3 py-2 font-medium">
                모든 업종의 AI 노출 준비도를 진단합니다
              </p>
            </div>
          </div>

          {/* PART 3 — 개선 방법은 동일 */}
          <div className="rounded-2xl border-2 border-blue-200 bg-blue-50 p-5 md:p-8">
            <h3 className="text-lg md:text-xl font-black text-gray-900 text-center mb-2">
              스마트플레이스부터 정비하는 것은 모든 업종 공통입니다
            </h3>
            <p className="text-sm text-gray-600 text-center mb-4">업종별 체크리스트와 문구 규칙은 업종에 맞게 따로 안내합니다. 스마트플레이스부터 시작하면 네이버 AI(AI 브리핑·AI탭)를 준비할 수 있습니다. ChatGPT·Gemini는 네이버 밖의 정보(구글 비즈니스 프로필·자체 사이트·외부 언급)도 함께 필요합니다</p>

            {/* SEO + AI 연결 메시지 */}
            <div className="rounded-xl border border-green-200 bg-green-50 px-4 py-3 mb-4 text-center">
              <p className="text-sm font-semibold text-green-800 break-keep">
                스마트플레이스·블로그를 잘 관리하면 <strong>네이버 검색 상위노출</strong>에도 도움이 될 수 있습니다
              </p>
              <p className="text-sm text-green-700 mt-1 break-keep">
                스마트플레이스 → 네이버 플레이스 탭 순위 상승 / 블로그 → VIEW탭 상위 노출 → AI 브리핑·AI탭 노출 가능성도 함께 높아집니다
              </p>
              <p className="text-sm text-green-700 mt-1.5">네이버 검색 순위는 네이버가 정한 기준에 따라 결정되며 보장되지 않습니다</p>
            </div>

            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 rounded-xl bg-white border border-blue-200 px-5 py-4">
              <p className="text-sm md:text-base font-bold text-gray-800 break-keep text-center sm:text-left">
                AEOlab이 4가지를 자동 점검하고 개선 순서를 알려드립니다
              </p>
              <Link
                href="/trial"
                className="flex-shrink-0 inline-flex items-center text-white text-sm font-bold px-5 py-2.5 rounded-xl transition-colors hover:bg-[#1D4ED8] whitespace-nowrap"
                style={{ background: "#2563EB" }}
              >
                무료 진단 시작 <ArrowRight className="w-4 h-4 ml-1" aria-hidden="true" />
              </Link>
            </div>
          </div>

          </MobileAccordion>
        </div>
      </section>

      {/* ── 4. HOW CUSTOMERS — AI 브리핑 3단계 (#F8FAFC) ── */}
      <section className="px-4 py-3 md:py-20" style={{ background: "#F8FAFC" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="네이버 AI 브리핑, 내 가게는 나옵니까? — 자세히 보기">
          <div className="text-center mb-6 md:mb-8 fade-up">
            <span className="inline-flex items-center gap-2 mb-3">
              <span className="text-sm font-bold tracking-widest" style={{ color: "#2563EB" }}>네이버 AI 브리핑 상세</span>
              <span className="text-sm bg-green-100 text-green-700 px-2 py-0.5 rounded-full font-semibold">음식점·카페·베이커리·바·숙박 전용</span>
            </span>
            <h2
              className="text-2xl md:text-3xl font-black tracking-tight break-keep"
              style={{ color: "#0F172A", letterSpacing: "-0.6px" }}
            >
              네이버 AI 브리핑, 내 가게는 나옵니까?
            </h2>
            <p className="text-sm mt-2 break-keep max-w-xl mx-auto" style={{ color: "#475569" }}>
              네이버 검색 상단에 자동으로 노출되는 AI 추천 박스 — 음식점·카페·베이커리·바·숙박 전용
            </p>
          </div>

          <div className="relative grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4 mb-5">
            {/* PC 전용 카드 사이 화살표 */}
            <div
              className="hidden md:flex absolute top-[44px] left-[calc(33.33%+2px)] items-center justify-center z-10"
              style={{ width: "calc(33.33% - 4px)" }}
              aria-hidden="true"
            >
              <svg width="40" height="16" viewBox="0 0 40 16" fill="none">
                <path d="M 0 8 L 32 8" stroke="#BFDBFE" strokeWidth="2" />
                <path d="M 28 4 L 36 8 L 28 12" stroke="#BFDBFE" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
              </svg>
            </div>
            <div
              className="hidden md:flex absolute top-[44px] left-[calc(66.66%+2px)] items-center justify-center z-10"
              style={{ width: "calc(33.33% - 4px)" }}
              aria-hidden="true"
            >
              <svg width="40" height="16" viewBox="0 0 40 16" fill="none">
                <path d="M 0 8 L 32 8" stroke="#BFDBFE" strokeWidth="2" />
                <path d="M 28 4 L 36 8 L 28 12" stroke="#BFDBFE" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
              </svg>
            </div>

            {/* ① 손님 검색 */}
            <div
              className="card-hover fade-up bg-white rounded-xl p-4 border"
              style={{ borderColor: "#E2E8F0", boxShadow: FLOAT_SHADOW }}
            >
              <p className="text-sm font-bold mb-2" style={{ color: "#45556C" }}>
                ① 손님이 네이버에서 검색
              </p>
              <div className="rounded-xl p-3 border mb-2" style={{ background: "#F8FAFC", borderColor: "#E2E8F0" }}>
                <div className="flex items-center gap-2 bg-white border rounded-lg px-2.5 py-1.5" style={{ borderColor: "#E2E8F0" }}>
                  <span className="text-green-700 font-black text-sm shrink-0">N</span>
                  <span className="text-sm flex-1 truncate" style={{ color: "#1E293B" }}>"강남 분위기 좋은 카페"</span>
                  <span className="text-sm shrink-0" style={{ color: "#45556C" }}>예시</span>
                </div>
              </div>
              <p className="text-sm" style={{ color: "#45556C" }}>손님은 이렇게 &apos;지역 + 원하는 조건&apos;으로 검색합니다</p>
            </div>

            {/* ② AI 브리핑 노출 */}
            <div
              className="card-hover fade-up bg-white rounded-xl p-4 border"
              style={{ borderColor: "#BFDBFE", boxShadow: FLOAT_SHADOW }}
            >
              <p className="text-sm font-bold mb-2" style={{ color: "#2563EB" }}>
                ② 네이버 AI 브리핑에 노출
              </p>
              <div className="rounded-xl p-3 border mb-2" style={{ background: "#EFF6FF", borderColor: "#BFDBFE" }}>
                <p className="text-sm font-bold mb-1.5" style={{ color: "#2563EB" }}>
                  AI 추천 카페{" "}
                  <span className="text-sm font-normal" style={{ color: "#475569" }}>예시 · 실제 화면 형식과 다를 수 있음</span>
                </p>
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-sm text-white rounded-lg px-2.5 py-1.5" style={{ background: "#2563EB" }}>
                    <span className="font-bold shrink-0">•</span>
                    <span className="font-bold">○○카페</span>
                    <span className="ml-auto shrink-0" style={{ color: "rgba(255,255,255,0.95)" }}>분위기 최고</span>
                  </div>
                  <div className="flex items-center gap-2 text-sm px-2 py-0.5" style={{ color: "#45556C" }}>
                    <span>•</span><span>△△커피</span>
                  </div>
                  <div className="flex items-center gap-2 text-sm px-2 py-0.5" style={{ color: "#45556C" }}>
                    <span>•</span><span>□□라운지</span>
                  </div>
                </div>
              </div>
              <p className="text-sm font-bold" style={{ color: "#2563EB" }}>플레이스 AI 브리핑 적용 후 클릭률 +27.4%</p>
              <p className="text-sm" style={{ color: "#45556C" }}>네이버 발표(2025.8.21) · 플레이스 AI 브리핑 적용 업체 · 도입 전후 비교 · 업종·지역에 따라 다를 수 있음</p>
            </div>

            {/* ③ 손님 방문 */}
            <div
              className="card-hover fade-up bg-white rounded-xl p-4 border"
              style={{ borderColor: "#6EE7B7", boxShadow: FLOAT_SHADOW }}
            >
              <p className="text-sm font-bold mb-2" style={{ color: "#007a55" }}>
                ③ 손님 방문
              </p>
              <div className="rounded-xl p-3 border mb-2 text-center py-4" style={{ background: "#ECFDF5", borderColor: "#6EE7B7" }}>
                <svg className="w-8 h-8 mx-auto mb-1.5" fill="none" stroke="#007a55" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
                </svg>
                <p className="text-sm font-black" style={{ color: "#065F46" }}>우리 가게 선택</p>
                <p className="text-sm mt-0.5" style={{ color: "#007a55" }}>AI 추천 → 신뢰 → 방문</p>
              </div>
              <p className="text-sm" style={{ color: "#45556C" }}>신뢰 있는 가게일수록 AI 추천 가능성이 높아집니다</p>
            </div>
          </div>

          <p className="text-center text-sm fade-up break-keep" style={{ color: "#45556C" }}>
            음식점·카페·베이커리·바·숙박업 등 가게 요약형 네이버 AI 브리핑 대상 업종 기준 ·{" "}
            <strong style={{ color: "#4F46E5" }}>그 외 업종도 블로그·콘텐츠 채택 시 글 모음형 AI 브리핑 노출 가능 + AI탭(업종 제한 발표 없음, 2026-06-25 정식 출시) + ChatGPT·Gemini·Google AI 가이드 자동 제공</strong>
          </p>
          <p className="text-center text-sm mt-2 fade-up break-keep" style={{ color: "#45556C" }}>
            AI 브리핑 노출은 네이버가 정한 기준으로 보장되지 않으며, 측정 시점·기기·로그인 상태에 따라 달라질 수 있습니다.
          </p>
          </MobileAccordion>
        </div>
      </section>

      {/* ── 4-B. AI탭 — 모든 업종 가능 (#FFFFFF) ──
            AI 브리핑(§4)이 업종 제한이 있어 비대상 업종 방문자가 이탈하는 문제를 보완하는 섹션.
            네이버 AI 브리핑과 네이버 AI탭은 다른 노출 경로임을 명확히 안내. */}
      <section className="px-4 py-3 md:py-16" style={{ background: "#FFFFFF" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="네이버 AI탭이란? 모든 사업장이 준비할 수 있는 새 검색 경로 — 자세히 보기">
          <div className="text-center mb-6 md:mb-8 fade-up">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#4F46E5" }}>
              네이버 AI탭 (검색결과 새 탭)
            </p>
            <h2
              className="text-2xl md:text-3xl font-black tracking-tight break-keep"
              style={{ color: "#0F172A", letterSpacing: "-0.6px" }}
            >
              AI탭: 모든 사업장이 준비할 수 있는 새 검색 경로
            </h2>
            <p className="text-sm mt-2 break-keep max-w-2xl mx-auto" style={{ color: "#475569" }}>
              2026-04-27 베타 출시 · 2026-06-25 정식 출시 (네이버 공식)
            </p>
          </div>

          {/* 비대상 업종 안심 callout — 학원·병원·미용실 등 방문자 이탈 방지 */}
          <div
            className="rounded-xl p-4 md:p-5 border mb-5 fade-up"
            style={{ borderColor: "#A5B4FC", background: "#EEF2FF" }}
          >
            <p className="text-sm md:text-base font-bold break-keep text-center" style={{ color: "#3730A3" }}>
              학원·병원·미용실·헬스장·법무사 등 — 가게 요약형 AI 브리핑 비대상이어도 글 모음형 AI 브리핑과 <span style={{ color: "#4F46E5" }}>AI탭</span> 노출을 준비할 수 있습니다
            </p>
          </div>

          {/* AI 브리핑 vs AI탭 상세 비교 */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 md:gap-6 mb-6">

            {/* ── AI 브리핑 카드 ── */}
            <div className="rounded-xl border-2 fade-up overflow-hidden" style={{ borderColor: "#BFDBFE", boxShadow: FLOAT_SHADOW }}>
              {/* 헤더 */}
              <div className="px-5 py-4" style={{ background: "#1D4ED8" }}>
                <div className="flex items-center gap-2 mb-1">
                  <Bot className="w-5 h-5 text-white" aria-hidden="true" />
                  <h3 className="text-base font-black text-white">네이버 AI 브리핑</h3>
                </div>
                <p className="text-sm font-semibold" style={{ color: "rgba(255,255,255,0.85)" }}>
                  검색하면 상단에 자동으로 뜨는 AI 추천 박스
                </p>
              </div>

              <div className="p-5" style={{ background: "#EFF6FF" }}>
                {/* 노출 대상 업종 */}
                <div className="mb-4">
                  <p className="text-sm font-bold text-blue-700 mb-2 uppercase tracking-wide">노출 대상 업종</p>
                  <div className="flex flex-wrap gap-2">
                    {[
                      { Icon: Utensils, label: "음식점" },
                      { Icon: Coffee, label: "카페" },
                      { Icon: Croissant, label: "베이커리" },
                      { Icon: Beer, label: "바·주점" },
                      { Icon: BedDouble, label: "숙박" },
                    ].map(({ Icon, label }) => (
                      <span key={label} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-sm font-semibold" style={{ background: "#DBEAFE", color: "#1E40AF" }}>
                        <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                        {label}
                      </span>
                    ))}
                  </div>
                  <div className="mt-2 flex items-center gap-1.5">
                    <span className="text-sm px-2 py-0.5 rounded-full font-semibold inline-flex items-center gap-1" style={{ background: "#FEE2E2", color: "#9F1239" }}><X className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" />프랜차이즈 가맹점 제외</span>
                    <span className="text-sm text-gray-600">(네이버 공식 정책)</span>
                  </div>
                </div>

                {/* 특징 */}
                <div>
                  <p className="text-sm font-bold text-blue-700 mb-2 uppercase tracking-wide">노출 특징</p>
                  <div className="space-y-2">
                    {[
                      { Icon: MapPin, text: "검색 결과 상단에 자동 표시 (표시 위치는 네이버가 정함)" },
                      { Icon: Ban, text: "광고와 별개로 노출될 수 있음 (네이버가 정한 기준에 따라)" },
                      { Icon: FileText, text: "핵심 조건: 소개글·소식·리뷰 확보 (기준 수치는 네이버가 공개하지 않음)" },
                    ].map(({ Icon, text }) => (
                      <div key={text} className="flex items-start gap-2">
                        <Icon className="w-4 h-4 mt-0.5 flex-shrink-0 text-blue-700" aria-hidden="true" />
                        <span className="text-sm text-gray-700 break-keep">{text}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* ── AI탭 카드 ── */}
            <div className="rounded-xl border-2 fade-up overflow-hidden" style={{ borderColor: "#A5B4FC", boxShadow: FLOAT_SHADOW }}>
              {/* 헤더 */}
              <div className="px-5 py-4" style={{ background: "#4F46E5" }}>
                <div className="flex items-center gap-2 mb-1">
                  <Sparkles className="w-5 h-5 text-white" aria-hidden="true" />
                  <h3 className="text-base font-black text-white">네이버 AI탭</h3>
                  <span className="text-sm font-bold px-2 py-0.5 rounded-full" style={{ background: "rgba(0,0,0,0.22)", color: "#fff" }}>정식 출시</span>
                </div>
                <p className="text-sm font-semibold" style={{ color: "rgba(255,255,255,0.85)" }}>
                  검색 탭에서 &apos;AI&apos;를 클릭하면 나오는 AI 답변
                </p>
              </div>

              <div className="p-5" style={{ background: "#EEF2FF" }}>
                {/* 노출 대상 업종 */}
                <div className="mb-4">
                  <p className="text-sm font-bold text-indigo-700 mb-2 uppercase tracking-wide">노출 대상 업종</p>
                  <div className="rounded-lg px-3 py-2.5" style={{ background: "#E0E7FF" }}>
                    <p className="text-sm font-black text-indigo-800 inline-flex items-center gap-1.5"><Building2 className="w-4 h-4" aria-hidden="true" />업종 제한 발표 없음 · 정식 출시</p>
                    <p className="text-sm text-indigo-600 mt-0.5">베타 2개월 만에 누적 사용자 400만(2026.06 보도), 월간 이용자 1천만(2026.8 실적발표 자료) · 2026-06-25 정식 출시 · AI 브리핑과는 다른 경로</p>
                  </div>
                  <div className="mt-2 flex items-center gap-1.5">
                    <span className="text-sm px-2 py-0.5 rounded-full font-semibold inline-flex items-center gap-1" style={{ background: "#D1FAE5", color: "#065F46" }}><Check className="w-3.5 h-3.5" strokeWidth={3} aria-hidden="true" />프랜차이즈 제외 조건은 공개된 바 없음</span>
                  </div>
                </div>

                {/* 특징 */}
                <div>
                  <p className="text-sm font-bold text-indigo-700 mb-2 uppercase tracking-wide">노출 특징</p>
                  <div className="space-y-2">
                    {[
                      { Icon: MousePointerClick, text: "검색 결과 탭에서 'AI' 클릭 시 답변에 내 가게 등장" },
                      { Icon: Globe, text: "업종 제한 발표 없음 — 모든 업종이 준비할 수 있음" },
                      { Icon: FileText, text: "노출 기준은 네이버가 공개하지 않음 — 스마트플레이스 정보와 후기·블로그가 답변의 근거가 될 수 있음" },
                    ].map(({ Icon, text }) => (
                      <div key={text} className="flex items-start gap-2">
                        <Icon className="w-4 h-4 mt-0.5 flex-shrink-0 text-indigo-700" aria-hidden="true" />
                        <span className="text-sm text-gray-700 break-keep">{text}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 안내 박스: AEOlab은 두 경로 모두 측정·가이드 */}
          <div
            className="rounded-xl p-4 md:p-5 border text-center fade-up"
            style={{ borderColor: "#C7D2FE", background: "#EEF2FF" }}
          >
            <p className="text-sm md:text-base font-bold mb-2" style={{ color: "#3730A3" }}>
              AEOlab은 내 업종에 맞는 노출 경로를 자동으로 파악해 가이드합니다
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-2 text-sm">
              <span className="rounded-full px-3 py-1 font-semibold" style={{ background: "#BFDBFE", color: "#1E40AF" }}>
                AI 브리핑 대상 업종 → AI 브리핑 5단계 가이드
              </span>
              <span className="hidden sm:inline text-gray-600">|</span>
              <span className="rounded-full px-3 py-1 font-semibold" style={{ background: "#C7D2FE", color: "#3730A3" }}>
                그 외 업종 → AI탭 + ChatGPT·Gemini·Google AI 가이드
              </span>
            </div>
          </div>

          <p className="text-center text-sm mt-4 fade-up break-keep" style={{ color: "#45556C" }}>
            AI 브리핑·AI탭 노출은 네이버가 정한 기준이며 보장되지 않습니다. 측정 시점·기기·로그인 상태에 따라 달라질 수 있습니다.
          </p>
          </MobileAccordion>
        </div>
      </section>

      {/* ── 4-C. 메커니즘 — 점검→개선→AI노출 인과관계 (2026-07-27 채널 설명 뒤로 재배치: 개요→브리핑상세→AI탭상세→종합기준 순) ── */}
      <section className="px-4 py-3 md:py-14" style={{ background: "#FFFFFF", borderBottom: "1px solid #E2E8F0" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="AEOlab이 점검하는 4가지 — 점검 기준 보기">
          <div className="text-center mb-10">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#2563EB" }}>AEOlab 점검 기준</p>
            <h2 className="text-2xl md:text-3xl font-black tracking-tight break-keep" style={{ color: "#0F172A", letterSpacing: "-0.6px" }}>
              AEOlab이 점검하는 기준은<br className="hidden md:block" /> 4가지입니다
            </h2>
            <p className="mt-3 text-sm md:text-base break-keep max-w-xl mx-auto" style={{ color: "#475569" }}>
              스마트플레이스 완성도·리뷰·키워드·블로그 콘텐츠 — 네이버는 AI 노출 기준을 공개하지 않습니다. AEOlab은 공개된 정보와 측정 결과를 바탕으로 이 4가지를 점검하며, 충실할수록 AI 노출에 유리한 조건이 됩니다(보장 아님). ChatGPT·Gemini는 네이버 밖의 정보(구글 비즈니스 프로필·자체 사이트·외부 언급)를 주로 참고합니다.
            </p>
          </div>

          {/* 3단계 흐름 */}
          <div className="relative">
            {/* 연결선 (PC) */}
            <div className="hidden md:block absolute top-[52px] left-[calc(16.66%+16px)] right-[calc(16.66%+16px)] h-0.5" style={{ background: "linear-gradient(90deg, #BFDBFE 0%, #A5B4FC 50%, #BFDBFE 100%)" }} aria-hidden="true" />

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-4">
              {/* ① AI 기준 */}
              <div className="flex flex-col items-center text-center">
                <div className="relative mb-4">
                  <div className="w-[104px] h-[104px] rounded-2xl flex flex-col items-center justify-center gap-1.5 shadow-md" style={{ background: "linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%)", border: "2px solid #BFDBFE" }}>
                    <ClipboardList className="w-7 h-7 text-blue-600" aria-hidden="true" />
                    <span className="text-sm font-bold text-blue-700">스마트플레이스</span>
                  </div>
                  <span className="absolute -top-2 -right-2 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black text-white" style={{ background: "#2563EB" }}>①</span>
                </div>
                <h3 className="text-base font-bold text-gray-900 mb-2">AEOlab은 4가지를 점검합니다</h3>
                <div className="rounded-xl border border-blue-100 bg-blue-50 p-3 w-full text-left">
                  <p className="text-sm font-semibold text-blue-700 mb-1.5">AEOlab 점검 4가지</p>
                  <div className="space-y-1.5">
                    {[
                      { label: "가. 스마트플레이스", desc: "소개글·사진·소식·예약 연동 완성도" },
                      { label: "나. 리뷰", desc: "리뷰 수·평점·최신성" },
                      { label: "다. 키워드", desc: "업종 관련 키워드 소개글·소식 포함 여부" },
                      { label: "라. 블로그·외부 콘텐츠", desc: "네이버 블로그·SNS 등 온라인 언급량" },
                    ].map(({ label, desc }) => (
                      <div key={label} className="flex items-start gap-1.5 text-left">
                        <span className="text-blue-600 text-sm font-bold flex-shrink-0 mt-0.5">{label}</span>
                        <span className="text-sm text-gray-600 break-keep">{desc}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* ② AEOlab 점검 */}
              <div className="flex flex-col items-center text-center">
                <div className="relative mb-4">
                  <div className="w-[104px] h-[104px] rounded-2xl flex flex-col items-center justify-center gap-1.5 shadow-md" style={{ background: "linear-gradient(135deg, #EEF2FF 0%, #E0E7FF 100%)", border: "2px solid #A5B4FC" }}>
                    <Search className="w-7 h-7 text-indigo-600" aria-hidden="true" />
                    <span className="text-sm font-bold text-indigo-700">AEOlab 진단</span>
                  </div>
                  <span className="absolute -top-2 -right-2 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black text-white" style={{ background: "#4F46E5" }}>②</span>
                </div>
                <h3 className="text-base font-bold text-gray-900 mb-2">AEOlab이 내 가게를 자동 점검합니다</h3>
                <div className="rounded-xl border border-indigo-100 bg-indigo-50 p-3 w-full text-left">
                  <p className="text-sm font-semibold text-indigo-700 mb-1.5">자동 진단 내용</p>
                  <div className="space-y-1">
                    {["항목별 노출 상태 진단 (양호·보통·주의)", "경쟁사 대비 부족한 부분 파악", GEMINI_LIVE ? "ChatGPT·Gemini 실제 언급 횟수" : "ChatGPT 실제 언급 횟수", "키워드 노출 현황 분석", "개선 우선순위 자동 제시"].map(item => (
                      <div key={item} className="flex items-center gap-1.5">
                        <span className="text-indigo-700 text-sm flex-shrink-0">▸</span>
                        <span className="text-sm text-gray-700 break-keep">{item}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* ③ 노출 가능성 개선 (결과 약속이 아니라 가능성 — 11-08) */}
              <div className="flex flex-col items-center text-center">
                <div className="relative mb-4">
                  <div className="w-[104px] h-[104px] rounded-2xl flex flex-col items-center justify-center gap-1.5 shadow-md" style={{ background: "linear-gradient(135deg, #ECFDF5 0%, #D1FAE5 100%)", border: "2px solid #6EE7B7" }}>
                    <TrendingUp className="w-7 h-7 text-green-700" aria-hidden="true" />
                    <span className="text-sm font-bold text-green-800 break-keep">노출 가능성 개선</span>
                  </div>
                  <span className="absolute -top-2 -right-2 w-6 h-6 rounded-full flex items-center justify-center text-sm font-black text-white" style={{ background: "#007a55" }}>③</span>
                </div>
                <h3 className="text-base font-bold text-gray-900 mb-2">개선하면 AI 추천 가능성이 높아집니다</h3>
                <div className="rounded-xl border border-green-100 bg-green-50 p-3 w-full text-left">
                  <p className="text-sm font-semibold text-green-700 mb-1.5">개선하면 기대할 수 있는 것</p>
                  <div className="space-y-1">
                    {["네이버 AI 브리핑에 나올 가능성 (대상 업종)", "네이버 AI탭 답변에 나올 가능성", GEMINI_LIVE ? "ChatGPT·Gemini 현황 정기 모니터링" : "ChatGPT 현황 정기 모니터링", "매주 자동 점검으로 변화를 확인", "경쟁사와의 차이를 비교해 개선 순서 확인"].map(item => (
                      <div key={item} className="flex items-center gap-1.5">
                        <Check className="w-4 h-4 flex-shrink-0 text-green-700" strokeWidth={3} aria-hidden="true" />
                        <span className="text-sm text-gray-700 break-keep">{item}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 요약 + CTA */}
          <div className="mt-8 rounded-2xl p-5 md:p-6 text-center" style={{ background: "linear-gradient(135deg, #1D4ED8 0%, #4F46E5 100%)" }}>
            <p className="text-base md:text-lg font-black text-white mb-1 break-keep">
              스마트플레이스·리뷰·키워드·블로그를 함께 관리하면 AI 추천 가능성이 높아집니다
            </p>
            <p className="text-sm mb-4" style={{ color: "rgba(255,255,255,0.92)" }}>
              AEOlab이 4가지 기준을 자동 점검하고 개선 순서를 알려드립니다 — 무료 진단
            </p>
            <a
              href="/trial"
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-bold text-blue-700 bg-white hover:bg-blue-50 transition-colors"
            >
              무료 진단 시작 <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </a>
          </div>
          </MobileAccordion>
        </div>
      </section>

      {/* ── 1-B. INLINE KEYWORD WIDGET — 가입 없이 즉시 체험 ── */}
      <InlineKeywordWidget />

      {/* ── 5. HOW AEOLAB — 대시보드 스크롤 연동 (#FFFFFF) ── */}
      <div className="px-4 py-3 md:p-0">
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="AEOlab이 실제로 어떻게 작동하는지 — 자세히 보기">
            <HowAeolabIntegrated />
          </MobileAccordion>
        </div>
      </div>

      {/* ── 5-A. 서비스 기능 명시 — AEOlab이 제공하는 것 ── */}
      <section className="px-4 py-3 md:py-14" style={{ background: "#F8FAFC", borderTop: "1px solid #E2E8F0" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="구독하면 이런 기능을 사용할 수 있습니다 — 전체 기능 보기">
          <div className="text-center mb-8">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#2563EB" }}>AEOlab 제공 기능</p>
            <h2 className="text-2xl md:text-3xl font-black tracking-tight break-keep" style={{ color: "#0F172A", letterSpacing: "-0.6px" }}>
              구독하면 이런 기능을 사용할 수 있습니다
            </h2>
            <p className="mt-2 text-sm md:text-base text-gray-600 break-keep">
              진단·경쟁사 비교·소개글 생성·블로그 진단·리뷰 답변·성장 리포트·알림까지
            </p>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 sm:gap-4">
            {[
              {
                Icon: Search,
                title: "AI 노출 자동 점검",
                desc: GEMINI_LIVE ? "네이버 AI·ChatGPT·Gemini·Google AI 4곳에서 내 가게가 나오는지 반복 측정해 언급 비율로 기록" : "네이버 AI·ChatGPT·Google AI에서 내 가게가 나오는지 반복 측정해 언급 비율로 기록 (Gemini 측정은 준비 중)",
                badge: "핵심",
                badgeColor: "#2563EB",
              },
              {
                Icon: BarChart3,
                title: "AI 노출 진단 & 변화 기록",
                desc: "스마트플레이스·리뷰·키워드·콘텐츠를 종합 진단. 양호·보통·주의 단계로 상태 파악, 30일 변화 그래프로 확인",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: Trophy,
                title: "경쟁사 비교 분석",
                desc: "인근 경쟁 가게들과 내 가게의 AI 노출 상태를 비교해요. 경쟁사 수치는 간이 추정이라 큰 차이만 알려드려요",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: ListChecks,
                title: "AI 맞춤 개선 가이드",
                desc: "내 가게 노출 진단과 경쟁사 분석을 바탕으로 AI가 우선순위 높은 개선 항목을 순서대로 안내",
                badge: "추천",
                badgeColor: "#7C3AED",
              },
              {
                Icon: PenLine,
                title: "소개글 · 콘텐츠 자동 생성",
                desc: "AI가 내 업종에 맞는 스마트플레이스 소개글 초안을 자동 작성. 검색 태그·FAQ·소식 콘텐츠도 생성",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: Newspaper,
                title: "블로그 진단",
                desc: "내 블로그 포스트가 네이버 AI 브리핑에 실제로 언급되고 있는지 포스트 단위로 확인. 네이버·ChatGPT 등 4곳에서 언급된 현황과 경쟁사 비교로 개선 방향 제시",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: MessageSquareText,
                title: "리뷰 답변 초안 자동 생성",
                desc: "손님 리뷰에 AI가 자동으로 맞춤 답변 초안 작성. 리뷰 키워드 분석 및 감정 파악 포함",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: TrendingUp,
                title: "성장 리포트",
                desc: "월간 AI 노출 변화를 분석. 내가 한 일과 그 결과를 시간순으로 보여줘 어떤 개선이 효과가 있었는지 확인",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: KeyRound,
                title: "키워드 순위 추적",
                desc: "설정한 키워드가 네이버 검색 첫 화면(광고 제외)에서 몇 위에 노출되는지 자동 측정. 요금제에 따라 주 1회~3회 업데이트",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: Bell,
                title: "카카오 노출 변화 알림",
                desc: "노출 단계가 바뀌면 카카오톡으로 알려드려요(설정에서 알림 켜기). 경쟁 가게의 큰 변화도 감지해 알려드려요",
                badge: null,
                badgeColor: "",
              },
              {
                Icon: ShieldCheck,
                title: "ChatGPT 광고 대비 안내",
                desc: "ChatGPT에 광고가 붙기 시작할 때 어떻게 대응할지 안내합니다",
                badge: "Pro+",
                badgeColor: "#7C3AED",
              },
            ].map(({ Icon, title, desc, badge, badgeColor }) => (
              <div key={title} className="rounded-xl border border-gray-200 bg-white p-3 sm:p-5 shadow-sm hover:shadow-md transition-shadow">
                <div className="flex items-start justify-between mb-2 sm:mb-3">
                  <span className="w-10 h-10 rounded-xl flex items-center justify-center bg-blue-50 text-blue-600"><Icon className="w-5 h-5" aria-hidden="true" /></span>
                  {badge && (
                    <span className="text-sm font-bold px-2 py-0.5 rounded-full text-white" style={{ background: badgeColor }}>
                      {badge}
                    </span>
                  )}
                </div>
                <h3 className="text-sm font-bold text-gray-900 mb-1 break-keep">{title}</h3>
                <p className="text-sm text-gray-600 leading-snug break-keep [overflow-wrap:anywhere]">{desc}</p>
              </div>
            ))}
          </div>

          <div className="mt-6 rounded-xl border border-blue-100 bg-blue-50 px-5 py-3.5 flex flex-col sm:flex-row items-center justify-between gap-3">
            <p className="text-sm font-semibold text-blue-800 break-keep">
              Basic 첫 달 8,950원부터 시작 · 7일 이내 첫 측정(자동 측정 포함)·가이드 생성 전이면 100% 환불
            </p>
            <a href="/signup" className="flex-shrink-0 inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-bold text-white transition-colors" style={{ background: "#2563EB" }}>
              구독 시작하기 <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </a>
          </div>
          </MobileAccordion>
        </div>
      </section>

      {/* ── 5-B. DASHBOARD PREVIEW — 구독 가치 미리보기 (#F8FAFC) ── */}
      <section className="py-3 md:py-16 px-4" style={{ background: "#F8FAFC" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="대시보드 미리보기 — 예시 화면 보기">
          <div className="text-center mb-7 fade-up">
            <p className="text-sm font-bold tracking-widest mb-2" style={{ color: "#2563EB" }}>
              대시보드 미리보기
            </p>
            <h2
              className="text-2xl md:text-3xl font-black tracking-tight break-keep"
              style={{ color: "#0F172A", letterSpacing: "-0.6px" }}
            >
              구독하면 매주 이런 인사이트를 받게 됩니다
            </h2>
            <p className="text-sm mt-2 break-keep" style={{ color: "#475569" }}>
              자동 측정 · 카카오 알림 · AI 개선 가이드 — 한 번 설정하면 알아서 관리
            </p>
            <Link
              href="/showcase"
              className="inline-flex items-center gap-1 text-sm font-semibold mt-3 hover:underline"
              style={{ color: "#2563EB" }}
            >
              예시 말고 실제 구독 사업장 화면이 궁금하다면 <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Link>
          </div>
          <DashboardPreview />
          </MobileAccordion>
        </div>
      </section>

      {/* ── 6. WHY NOT DIY — ChatGPT 직접 vs AEOlab (#F8FAFC) ── */}
      <div className="px-4 py-3 md:p-0" style={{ background: "#F8FAFC" }}>
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="무료 AI로 직접 하면 되지 않나요? — 비교 보기">
            <ChatGPTCompareSection />
          </MobileAccordion>
        </div>
      </div>

      {/* ── 7. vs OTHERS — AEO vs 기존 방법 비교 (#FFFFFF) ── */}
      <div className="px-4 py-3 md:p-0">
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="AEOlab만의 기능 — 기존 방법과 비교 보기">
            <AEOCompareSection />
          </MobileAccordion>
        </div>
      </div>

      {/* ── 1-C. AD COST CALCULATOR SECTION ──
            (구 8-B FreeToolsSection 삭제 — 키워드 생성기는 위 InlineKeywordWidget과,
             광고비 계산기는 바로 아래 이 섹션과 완전 중복이라 2026-07-26 제거) ── */}
      <section className="px-4 py-8 md:py-12" style={{ background: "#F8FAFC", borderBottom: "1px solid #E2E8F0" }}>
        <div className="max-w-[1020px] mx-auto">
          <div className="bg-white rounded-xl border border-blue-100 shadow-sm p-5 md:p-7 flex flex-col md:flex-row items-center md:items-start gap-5 md:gap-8">
            {/* 좌측: 텍스트 */}
            <div className="flex-1 text-center md:text-left">
              <p className="text-sm font-bold tracking-widest mb-1" style={{ color: "#2563EB" }}>
                광고비 점검
              </p>
              <h2
                className="text-xl md:text-2xl font-black break-keep mb-2"
                style={{ color: "#0F172A", letterSpacing: "-0.4px" }}
              >
                내 광고비, 한 달에 얼마나 쓰고 있나요?
              </h2>
              <p className="text-sm md:text-base break-keep" style={{ color: "#45556C" }}>
                월·연 광고 지출을 계산해 보고 AEOlab 구독료(월 {PLAN_PRICES.basic.toLocaleString()}원부터)와 나란히 비교해 보세요.
              </p>
              <p className="text-sm mt-1 break-keep" style={{ color: "#45556C" }}>
                AEOlab은 광고를 대신하지 않습니다. 광고와 별개로 AI 답변에 나올 준비 상태를 점검하는 서비스입니다.
              </p>
            </div>

            {/* 우측: CTA */}
            <div className="flex flex-col items-center md:items-start gap-3 shrink-0">
              <Link
                href="/tools/ad-cost-calculator"
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-bold text-white transition-colors"
                style={{ background: "#2563EB" }}
              >
                직접 계산해보기 <ArrowRight className="w-4 h-4" aria-hidden="true" />
              </Link>
              <p className="text-sm" style={{ color: "#45556C" }}>
                내 광고비로 계산
              </p>
            </div>
          </div>
          <p className="mt-4 text-center text-sm break-keep" style={{ color: "#45556C" }}>
            가게 운영에 바로 쓰는 무료 도구도 있어요:{" "}
            <Link href="/tools" className="inline-block py-2 font-bold underline" style={{ color: "#2563EB" }}>
              사장님 계산기
            </Link>
            {" · "}
            <Link href="/area" className="inline-block py-2 font-bold underline" style={{ color: "#2563EB" }}>
              우리 동네 상권
            </Link>
          </p>
        </div>
      </section>

      {/* ── 9. FAQ (#F8FAFC) ── */}
      <div style={{ background: "#F8FAFC" }}>
        <FAQSection />
      </div>
      {/* FAQ 하단 소프트 CTA */}
      <div className="text-center py-5 px-4 fade-up" style={{ background: "#F8FAFC", borderTop: "1px solid #E2E8F0" }}>
        <p className="text-sm" style={{ color: "#475569" }}>
          아직 망설이고 있다면,{" "}
          <a href="/trial" className="font-bold underline" style={{ color: "#7C3AED" }}>
            무료 진단
          </a>
          은 회원가입 없이 바로 가능합니다
        </p>
      </div>

      {/* ── 8. PRICE — 가격 앵커 (#EFF6FF) ── */}
      <section className="py-12 md:py-20 px-4" style={{ background: "#EFF6FF", borderTop: "1px solid #BFDBFE" }}>
        <PricingAnchorTracker />
        <div className="max-w-[1020px] mx-auto">
          <div className="grid grid-cols-2 gap-3 md:gap-6 items-center">
            <div
              className="text-center border-r pr-3 md:pr-6"
              style={{ borderColor: "#BFDBFE" }}
            >
              <p className="text-sm mb-0.5 font-medium" style={{ color: "#45556C" }}>무료 진단</p>
              <p
                className="text-2xl md:text-3xl lg:text-4xl font-black break-keep"
                style={{
                  color: "#45556C",
                  fontFamily: "var(--font-pretendard,'Pretendard Variable',sans-serif)",
                }}
              >
                0원
              </p>
              <p className="text-sm mt-0.5" style={{ color: "#45556C" }}>가입·카드 없이 1회</p>
            </div>
            <div className="text-center pl-3 md:pl-6">
              <p className="text-sm font-bold mb-0.5 tracking-wider" style={{ color: "#2563EB" }}>AEOlab</p>
              <p
                className="text-2xl md:text-3xl lg:text-4xl font-black"
                style={{
                  color: "#0F172A",
                  letterSpacing: "-1px",
                  fontFamily: "var(--font-pretendard,'Pretendard Variable',sans-serif)",
                }}
              >
                월 17,900원
              </p>
              <span
                className="inline-flex items-center gap-1 text-sm font-bold px-3 py-1 rounded-full mt-1"
                style={{ background: "#ECFDF5", color: "#065F46", border: "1px solid #6EE7B7" }}
              >
                <Check size={12} strokeWidth={3} aria-hidden="true" /> 첫 달 8,950원
              </span>
              <p className="text-sm mt-2" style={{ color: "#475569" }}>AI 노출 진단·개선<br className="sm:hidden" /> 시작</p>
              <div className="flex items-center gap-1 mt-2 flex-wrap justify-center">
                <span
                  className="inline-flex items-center gap-1 text-sm px-3 py-1 rounded-xl border break-keep text-center"
                  style={{ color: "#065F46", background: "#ECFDF5", borderColor: "#6EE7B7" }}
                >
                  <Check size={10} strokeWidth={2.5} className="shrink-0" />7일 내 환불 (첫 측정 전)
                </span>
              </div>
            </div>
          </div>
          {/* 요금제 한눈에 보기 — lib/plans.ts 단일 소스 (2026-10-07 신설, 상세는 /pricing) */}
          <div className="mt-8 md:mt-10">
            <MobileAccordion label="요금제 한눈에 보기 — Basic·Pro·창업패키지" defaultOpen>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4">
                {[PLANS[1], PLANS[2], PLANS[4]].map((plan) => (
                  <div
                    key={plan.name}
                    className="rounded-2xl bg-white p-5 md:p-6 flex flex-col"
                    style={{
                      border: plan.highlight ? "2px solid #2563EB" : "1px solid #BFDBFE",
                      boxShadow: plan.highlight ? "0 8px 28px rgba(37,99,235,0.15)" : "none",
                    }}
                  >
                    <span
                      className="self-start text-sm font-bold px-3 py-1 rounded-full"
                      style={plan.highlight ? { background: "#2563EB", color: "#fff" } : { background: "#EFF6FF", color: "#1D4ED8" }}
                    >
                      {plan.badge}
                    </span>
                    <p className="mt-3 text-2xl font-black" style={{ color: "#0F172A" }}>{plan.name}</p>
                    <p className="mt-1 text-base break-keep" style={{ color: "#475569" }}>{plan.description}</p>
                    <p className="mt-4 flex items-baseline gap-1" style={{ color: "#0F172A" }}>
                      <span className="text-3xl font-black">{plan.price.replace("원", "")}</span>
                      <span className="text-base" style={{ color: "#475569" }}>원 {plan.period}</span>
                    </p>
                    {plan.name === "Basic" && (
                      <span
                        className="mt-2 self-start text-sm font-bold px-3 py-1 rounded-lg"
                        style={{ background: "#DDF7EA", color: "#0B6B45" }}
                      >
                        첫 달은 반값, {FIRST_MONTH_DISCOUNT_PRICES.basic.toLocaleString()}원
                      </span>
                    )}
                    <ul className="mt-4 space-y-2 flex-1">
                      {plan.highlights.slice(0, 2).map((f) => (
                        <li key={f.title} className="flex items-start gap-2 text-[15px] break-keep" style={{ color: "#334155" }}>
                          <Check className="w-4 h-4 mt-1 shrink-0 text-blue-600" strokeWidth={3} aria-hidden="true" />
                          <span>{f.title}</span>
                        </li>
                      ))}
                    </ul>
                    <Link
                      href={`/pricing#plan-${plan.name}`}
                      className="mt-5 inline-flex items-center justify-center min-h-12 rounded-xl text-base font-bold transition-colors hover:bg-blue-100"
                      style={{ background: "#EFF6FF", color: "#1D4ED8" }}
                    >
                      자세히 보기 <ArrowRight className="w-4 h-4" aria-hidden="true" />
                    </Link>
                  </div>
                ))}
              </div>
              <p className="mt-4 text-center text-base break-keep" style={{ color: "#475569" }}>
                가게가 여러 곳이거나 대행사라면{" "}
                <Link href="/pricing#plan-Biz" className="font-bold underline" style={{ color: "#1D4ED8" }}>
                  Biz 월 {PLAN_PRICES.biz.toLocaleString()}원 (문의)
                </Link>
              </p>
            </MobileAccordion>
          </div>

          <div className="mt-6 text-center">
            <Link
              href="/pricing"
              className="inline-flex items-center gap-1 text-white text-base font-bold px-7 py-3 rounded-xl transition-all hover:scale-105"
              style={{
                background: "linear-gradient(135deg, #2563EB 0%, #7C3AED 100%)",
                boxShadow: "0 4px 20px rgba(124,58,237,0.30)",
              }}
            >
              요금제 자세히 보기 <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Link>
            <p className="text-sm mt-1.5" style={{ color: "#475569" }}>
              Basic 첫 달 8,950원 · 7일 이내 첫 측정(자동 측정 포함)·가이드 생성 전이면 100% 환불
            </p>
          </div>
        </div>
      </section>

      {/* ── 9-C. AGENCY SERVICE — 대행 서비스 (#FFFBEB) ── */}
      <div className="px-4 py-3 md:p-0">
        <div className="max-w-[1020px] mx-auto">
          <MobileAccordion label="직접 할 시간이 없다면 — 전문가 대행 서비스 보기">
            <AgencyServiceSection />
          </MobileAccordion>
        </div>
      </div>

      {/* ── 10. FINAL CTA — 다크+그라디언트 ── */}
      <section
        className="py-14 md:py-20 px-4 relative overflow-hidden"
        style={{ background: "linear-gradient(135deg, #080D1A 0%, #0F1F5C 50%, #1D4ED8 100%)" }}
      >
        {/* 배경 오브 */}
        <div className="absolute inset-0 pointer-events-none" aria-hidden="true">
          <div style={{ position: "absolute", width: "500px", height: "400px", top: "-80px", right: "-60px", background: "radial-gradient(ellipse at center, rgba(124,58,237,0.35) 0%, transparent 70%)", filter: "blur(60px)" }} />
          <div style={{ position: "absolute", width: "300px", height: "300px", bottom: "-40px", left: "10%", background: "radial-gradient(ellipse at center, rgba(37,99,235,0.25) 0%, transparent 70%)", filter: "blur(50px)" }} />
        </div>
        <div className="max-w-[680px] mx-auto text-center fade-up relative">
          <p className="text-sm font-bold tracking-widest mb-3" style={{ color: "#93C5FD" }}>
            지금 시작하세요
          </p>
          <h2
            className="text-2xl md:text-3xl font-black tracking-tight mb-4 leading-tight break-keep"
            style={{ color: "#FFFFFF", letterSpacing: "-0.8px" }}
          >
            내 가게, AI 검색에 나올<br />준비부터 확인하세요
          </h2>
          {/* 배지 3개 — 아이콘 + 텍스트 */}
          <div className="flex items-center justify-center gap-4 flex-wrap mb-8">
            {[
              { icon: Lock, text: "가입 불필요" },
              { icon: CreditCard, text: "카드 없이" },
              { icon: Clock, text: "무료 진단" },
            ].map(({ icon: Icon, text }) => (
              <span
                key={text}
                className="flex items-center gap-1.5 text-sm font-medium"
                style={{ color: "rgba(255,255,255,0.75)" }}
              >
                <Icon size={14} strokeWidth={2} />
                {text}
              </span>
            ))}
          </div>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
            <TrackedCTA
              href="/trial"
              location="final"
              label="trial_start"
              className="inline-flex items-center gap-2 text-sm md:text-base font-bold px-8 py-3.5 rounded-xl transition-all hover:scale-105 hover:shadow-lg"
              style={{ background: "#FFFFFF", color: "#0F172A", boxShadow: "0 4px 20px rgba(0,0,0,0.3)" }}
            >
              무료 진단 시작
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M14 5l7 7m0 0l-7 7m7-7H3" />
              </svg>
            </TrackedCTA>
            <Link
              href="/pricing"
              className="inline-flex items-center gap-2 text-sm font-medium px-6 py-3.5 rounded-xl border transition-colors hover:bg-white/10"
              style={{ color: "rgba(255,255,255,0.88)", borderColor: "rgba(255,255,255,0.20)" }}
            >
              요금제 보기
            </Link>
          </div>
        </div>
      </section>

      <SiteFooter />

      {/* 모바일 전용 FAQ floating 버튼 (랜딩 페이지 한정) */}
      <HelpFAQFloat boardLink />
    </main>
  );
}
