'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { AlertCircle, ArrowRight, ChevronRight, CheckCircle2, Bell } from 'lucide-react'
import ActionResultCard, { type ActionCompletion } from '@/components/dashboard/ActionResultCard'
import type { CompetitorChange } from '@/lib/api'
import { scrollToSection } from '@/components/dashboard/DashboardHeroCard'

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:8000'

// gap_analyzer.py _DIMENSION_LABELS 키와 일치
const DIMENSION_MESSAGES: Record<string, {
  reason: string
  action: string
  /** 반영까지 걸리는 기간 안내(참고값) — '참고' 박스에 행동 문장 대신 이것만 덧붙인다 */
  period?: string
  link: string
  linkLabel: string
}> = {
  keyword_gap_score: {
    reason: '경쟁 가게보다 업종 키워드가 부족해 검색에서 순위가 밀리고 있습니다',
    action: '소개글 Q&A에 빠진 키워드를 추가하면 네이버·AI 검색에서 내 가게가 더 잘 검색됩니다',
    link: '/guide',
    linkLabel: '없는 키워드 확인하기',
  },
  review_quality: {
    reason: '리뷰 수·키워드가 경쟁 상위 가게보다 부족해 검색 노출이 낮습니다',
    action: '리뷰 답변에 가게 특징 키워드를 한 줄 추가하면 네이버가 내 가게를 더 잘 파악합니다',
    link: '/guide',
    linkLabel: '리뷰 답변 초안 보기',
  },
  smart_place_completeness: {
    reason: '스마트플레이스 정보가 부족해 네이버가 내 가게를 제대로 소개하지 못합니다',
    action: '소개글 Q&A·소식을 채우면 네이버 검색에서 내 가게 정보가 더 잘 나타납니다',
    link: '/guide',
    linkLabel: '소개글 편집하러 가기',
  },
  naver_exposure_confirmed: {
    reason: '네이버 AI 검색에서 아직 내 가게가 검색 결과에 나타나지 않았습니다',
    action: '소개글에 Q&A 3가지를 추가하면 네이버가 내 가게를 검색 결과에 포함시킵니다',
    link: '/guide',
    linkLabel: '소개글 Q&A 복사하러 가기',
  },
  multi_ai_exposure: {
    reason: 'ChatGPT·Gemini AI 검색에서 내 가게 노출이 낮습니다',
    action: 'Google 비즈니스 프로필 무료 등록이 첫 단계입니다. Gemini는 2~4주, ChatGPT는 수개월~1년 소요됩니다.',
    period: 'Gemini는 2~4주, ChatGPT는 수개월~1년 정도 걸릴 수 있어요. 기간은 약속할 수 없습니다.',
    link: '/guide',
    linkLabel: '개선 가이드 보기',
  },
  schema_seo: {
    reason: '소개글·홈페이지 정보가 부족해 AI가 내 가게를 검색 결과에 포함하기 어렵습니다',
    action: '소개글 키워드를 점검하거나, 홈페이지가 있다면 AI용 가게 정보 코드를 추가하세요.',
    link: '/schema',
    linkLabel: 'AI 개선 도구 열기',
  },
}

interface Dimension {
  dimension_key: string
  dimension_label: string
  current_score: number
  max_score: number
  gap_to_top: number
  gap_reason: string
  priority: number
}

// INACTIVE 업종에서 "오늘 할 일"로 후순위 처리할 글로벌 채널 차원.
// (글로벌 노출은 수개월~1년 소요 — 사장님의 즉시 실행 미션으로는 네이버 quick-win 우선)
const GLOBAL_DIMS = new Set(["multi_ai_exposure", "schema_seo"])

/**
 * 최상위 미션 차원 선택.
 * deprioritizeGlobal=true(INACTIVE)면, 실제 개선 여지(gap_to_top>0)가 있는 차원 중
 * 네이버 차원을 글로벌 차원보다 우선. 네이버 갭이 없으면 글로벌을 그대로 노출(정직성 유지).
 */
function pickTopDimension(dims: Dimension[], deprioritizeGlobal: boolean): Dimension | null {
  const withGap = dims.filter((d) => d.gap_to_top > 0)
  const pool = withGap.length > 0 ? withGap : dims
  const sorted = [...pool].sort((a, b) => {
    if (deprioritizeGlobal) {
      const ag = GLOBAL_DIMS.has(a.dimension_key) ? 1 : 0
      const bg = GLOBAL_DIMS.has(b.dimension_key) ? 1 : 0
      if (ag !== bg) return ag - bg
    }
    return b.gap_to_top - a.gap_to_top
  })
  return sorted[0] ?? null
}

interface TodayTask {
  no: number
  title: string
  desc: string
  time: string
  link: string
}

interface Props {
  bizId: string
  token: string
  initialDimensions?: Dimension[]
  todayTasks: TodayTask[]
  /** 가이드가 오래됐을 때 할 일 아래에 붙이는 안내(없으면 null) */
  guideNote?: string | null
  actionCopyText: string | null
  topMissingKeyword: string | null
  /** INACTIVE 업종 — 글로벌 채널 차원을 오늘 미션에서 후순위로 */
  deprioritizeGlobal?: boolean
  /** 소개글·톡톡 메뉴 초안 도구를 쓸 수 있는 플랜인지 — 무료는 구역이 잠겨 있어 진입 줄을 그리지 않는다 */
  contentToolsAvailable?: boolean
}

export default function DailyMissionCard({
  bizId,
  token,
  initialDimensions,
  todayTasks,
  guideNote = null,
  actionCopyText,
  topMissingKeyword,
  deprioritizeGlobal = false,
  contentToolsAvailable = false,
}: Props) {
  // ── TopPriority 상태 ──
  const [topDimension, setTopDimension] = useState<Dimension | null>(null)
  const [topLoading, setTopLoading] = useState(true)
  const [dismissed, setDismissed] = useState(false)

  // ── ActionComplete 상태 ──
  const [actionCompleted, setActionCompleted] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState(false)
  const [actions, setActions] = useState<ActionCompletion[]>([])
  const [changes, setChanges] = useState<CompetitorChange[]>([])
  const [actionsLoaded, setActionsLoaded] = useState(false)

  // 콘텐츠 생성 도구(소개글·톡톡 메뉴 초안)는 접힌 구역 안에 있어 첫 화면에서 눈에 띄지 않는다 — 구역이 있을 때만 진입점을 보여 준다.
  const [hasContentSection, setHasContentSection] = useState(false)
  useEffect(() => {
    setHasContentSection(!!document.getElementById('section-content'))
  }, [])

  // TopPriority 로직
  useEffect(() => {
    const key = `top_action_dismissed_${bizId}`
    const today = new Date().toISOString().slice(0, 10)
    if (localStorage.getItem(key) === today) {
      setDismissed(true)
      setTopLoading(false)
      return
    }
    if (initialDimensions !== undefined) {
      setTopDimension(pickTopDimension(initialDimensions, deprioritizeGlobal))
      setTopLoading(false)
      return
    }
    fetch(`${BACKEND}/api/report/gap/${bizId}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.dimensions?.length > 0) {
          setTopDimension(pickTopDimension(data.dimensions as Dimension[], deprioritizeGlobal))
        }
      })
      .catch((e) => console.warn('[DailyMission/gap]', e))
      .finally(() => setTopLoading(false))
  }, [bizId, token, initialDimensions, deprioritizeGlobal])

  // ActionComplete 데이터 로드
  useEffect(() => {
    if (!bizId || !token) return
    Promise.all([
      fetch(`${BACKEND}/api/actions/biz/${bizId}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => {
          if (!r.ok) {
            if (r.status !== 404) console.warn('[DailyMission/actions] HTTP', r.status)
            return []
          }
          return r.json()
        })
        .catch((e) => { console.warn('[DailyMission/actions]', e); return [] }),
      fetch(`${BACKEND}/api/competitors/${bizId}/changes`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => (r.ok ? r.json() : []))
        .catch(() => []),
    ]).then(([actionData, changeData]) => {
      setActions(Array.isArray(actionData) ? actionData : [])
      setChanges(Array.isArray(changeData) ? changeData : [])
      setActionsLoaded(true)
    })
  }, [bizId, token])

  const handleDismiss = () => {
    const key = `top_action_dismissed_${bizId}`
    const today = new Date().toISOString().slice(0, 10)
    localStorage.setItem(key, today)
    setDismissed(true)
  }

  const handleActionComplete = async () => {
    if (!actionCopyText || submitting) return
    setSubmitting(true)
    setSubmitError(false)
    try {
      const res = await fetch(`${BACKEND}/api/actions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          business_id: bizId,
          action_type: 'faq_keyword',
          keyword: topMissingKeyword || '',
          action_text: actionCopyText,
        }),
      })
      if (res.ok) {
        setActionCompleted(true)
        const updated = await fetch(`${BACKEND}/api/actions/biz/${bizId}`, {
          headers: { Authorization: `Bearer ${token}` },
        })
          .then((r) => (r.ok ? r.json() : []))
          .catch(() => [])
        setActions(Array.isArray(updated) ? updated : [])
      }
    } catch (e) {
      console.error('action complete error', e)
      setSubmitError(true)
    } finally {
      setSubmitting(false)
    }
  }

  const msg =
    !dismissed && topDimension
      ? (DIMENSION_MESSAGES[topDimension.dimension_key] ?? {
          reason: topDimension.gap_reason || 'AI 노출 점수를 높일 수 있습니다',
          action: '개선 가이드에서 방법을 확인하세요',
          link: '/guide',
          linkLabel: '가이드 보기',
        })
      : null

  const improvablePoints =
    topDimension && topDimension.gap_to_top > 0 ? Math.round(topDimension.gap_to_top) : null

  const hasReasonSection = !dismissed && (topLoading || msg)
  const hasTasks = todayTasks.length > 0
  const hasBottomSection = hasTasks || actionCopyText != null

  // 경쟁 대비 부족 영역(gap 엔진)은 '무엇을 할지'가 아니라 '어디가 비어 있는지'만 알려 준다.
  // 오늘 할 일(guide·점수 항목 엔진)과 출처가 달라 행동 문장(action)까지 함께 보이면 1순위가 둘로 읽혔다.
  const reasonBlock = dismissed ? null : topLoading ? (
    <div className="rounded-xl bg-amber-50 p-4 mb-4 animate-pulse">
      <div className="h-4 bg-amber-200 rounded w-1/3 mb-2" />
      <div className="h-5 bg-amber-200 rounded w-2/3" />
    </div>
  ) : msg ? (
    <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 mb-4">
      <div className="flex items-start gap-3">
        <AlertCircle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <p className="text-sm font-bold text-amber-900 mb-0.5">참고 · 개선 여지가 큰 영역</p>
          <p className="text-base font-semibold text-amber-800 mb-2 break-keep">{msg.reason}</p>
          {'period' in msg && msg.period && (
            <p className="text-sm text-amber-700 mb-2">{msg.period}</p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href={msg.link}
              className="inline-flex items-center gap-1.5 bg-amber-700 hover:bg-amber-800 text-white text-sm font-semibold px-4 py-2 rounded-xl transition-colors"
            >
              {msg.linkLabel}
              <ArrowRight className="w-4 h-4" />
            </Link>
            <button
              onClick={handleDismiss}
              className="text-sm text-amber-700 underline hover:text-amber-800"
            >
              오늘 하루 숨기기
            </button>
          </div>
        </div>
        {improvablePoints != null && (
          <div className="shrink-0 text-right">
            <p className="text-sm text-amber-700">개선 여지</p>
            <p className={`text-base font-bold leading-tight mt-0.5 px-2 py-1 rounded-full ${
              improvablePoints >= 10
                ? "bg-red-100 text-red-700"
                : improvablePoints >= 5
                ? "bg-amber-100 text-amber-700"
                : "bg-yellow-100 text-yellow-700"
            }`}>
              {improvablePoints >= 10 ? "높음" : improvablePoints >= 5 ? "중간" : "있음"}
            </p>
          </div>
        )}
      </div>
    </div>
  ) : null

  if (!hasReasonSection && !hasBottomSection) return null

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">

      {/* 할 일이 없을 때만 맨 위에 둔다 — 할 일이 있으면 아래 목록 다음에 '참고'로 표시(두 박스가 서로 다른 행동을 지시하던 문제, 2026-12-10) */}
      {!hasTasks && reasonBlock && <div className="p-4 md:p-5 pb-0">{reasonBlock}</div>}

      {/* ── 중하단: 할 일 + ActionComplete ── */}
      {hasBottomSection && (
        <div className="p-4 md:p-5">

          {/* 오늘 할 일 목록 */}
          {hasTasks && (
            <>
              <h2 className="text-lg font-bold text-gray-900 mb-3">오늘 할 일</h2>
              <div className="space-y-2 mb-4">
                {todayTasks.map((task, idx) => (
                  <Link
                    key={task.no}
                    href={task.link}
                    className="flex items-start gap-3 p-3 rounded-xl hover:bg-gray-50 border border-gray-100 transition-colors"
                  >
                    <span
                      className={`w-7 h-7 rounded-full flex items-center justify-center text-sm font-bold shrink-0 ${
                        idx === 0
                          ? 'bg-amber-100 text-amber-700'
                          : 'bg-gray-100 text-gray-600'
                      }`}
                    >
                      {idx + 1}
                    </span>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-0.5 flex-wrap">
                        {idx === 0 && (
                          <span className="text-sm font-bold bg-amber-100 text-amber-900 px-2 py-0.5 rounded-full">오늘 먼저</span>
                        )}
                        <span className="text-sm font-bold text-gray-700">{task.title}</span>
                        <span className="text-sm text-gray-600">({task.time})</span>
                      </div>
                      <p className="text-sm text-gray-600">{task.desc}</p>
                    </div>
                    <ChevronRight className="w-4 h-4 text-gray-600 shrink-0 mt-1.5" />
                  </Link>
                ))}
              </div>
              {guideNote && (
                <p className="text-sm text-gray-600 mb-4">
                  {guideNote}{' '}
                  <Link href="/guide" className="font-semibold text-blue-700 underline underline-offset-2">가이드 보기</Link>
                </p>
              )}
              {reasonBlock}
            </>
          )}

          {/* 소개글·톡톡 메뉴 초안 — 접힌 '콘텐츠 생성 도구' 구역을 열어 준다 */}
          {hasContentSection && contentToolsAvailable && (
            <button
              type="button"
              onClick={() => scrollToSection('section-content')}
              className="w-full text-left flex items-center justify-between gap-3 p-3 rounded-xl border border-gray-200 hover:bg-gray-50 mb-4 transition-colors"
            >
              <div className="min-w-0">
                <p className="text-sm font-bold text-gray-800">소개글·톡톡 메뉴 초안 열기</p>
                <p className="text-sm text-gray-600 mt-0.5">직접 확인한 내용으로 빈칸을 채워 복사해 쓰세요</p>
              </div>
              <ChevronRight className="w-4 h-4 text-gray-600 shrink-0" />
            </button>
          )}

          {/* 경쟁사 변화 알림 */}
          {actionsLoaded && changes.length > 0 && (
            <div className="bg-orange-50 border border-orange-200 rounded-xl p-4 flex items-start gap-3 mb-3">
              <Bell className="w-5 h-5 text-orange-700 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <p className="font-semibold text-orange-900 text-sm">경쟁사 변화 감지</p>
                {changes.map((c) => (
                  <p key={c.id} className="text-sm text-orange-700 mt-1 leading-relaxed">
                    <span className="font-medium">{c.name}</span>이(가) {c.change_summary}
                  </p>
                ))}
                <a
                  href="/competitors"
                  className="text-sm text-orange-700 underline mt-2 inline-block"
                >
                  경쟁사 현황 보기 &rarr;
                </a>
              </div>
            </div>
          )}

          {/* 완료 버튼 */}
          {actionCopyText && (
            actionCompleted ? (
              <div className="flex items-center gap-2 text-green-700 text-sm font-semibold bg-green-50 border border-green-200 rounded-lg px-4 py-3 mb-3">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                완료! 다음 측정에서 개선 효과를 확인해보세요{" "}
                {topDimension?.dimension_key === "multi_ai_exposure"
                  ? "(ChatGPT 수개월~1년, Gemini 2~4주 소요)"
                  : topDimension?.dimension_key === "schema_seo"
                  ? "(Google/Gemini 2~4주, ChatGPT 수개월~1년 소요)"
                  : "(네이버 반영까지 2~4주 소요)"}
              </div>
            ) : (
              <div>
                <button
                  onClick={handleActionComplete}
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 bg-green-700 hover:bg-green-800 disabled:opacity-60 text-white text-sm font-semibold px-4 py-2 rounded-lg transition-colors mb-3"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  {submitting ? '저장 중...' : '완료했어요 ✓'}
                </button>
                {submitError && (
                  <p className="text-sm text-red-700 mb-3">저장하지 못했습니다. 다시 시도해주세요.</p>
                )}
              </div>
            )
          )}

          {/* 행동 결과 카드 */}
          {actionsLoaded && actions.length > 0 && (
            <ActionResultCard actions={actions} />
          )}
        </div>
      )}
    </div>
  )
}
