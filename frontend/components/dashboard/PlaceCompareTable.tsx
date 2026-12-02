"use client";

import { useState, useEffect, useRef } from "react";
import { getSafeSession } from "@/lib/supabase/client";
import { RefreshCw, CheckCircle2, XCircle, AlertTriangle, Loader2, ChevronUp, ChevronDown, Star, Lightbulb } from "lucide-react";

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

interface CompareRow {
  field: string;
  label: string;
  type: "number" | "bool" | "rating";
  mine: number | boolean | null;
  competitors: Array<{ id?: string; name: string; value: number | boolean | null; synced?: boolean }>;
  needs_action: boolean;
  action_hint?: string;
}

interface PlaceCompareData {
  rows: CompareRow[];
  gaps: Array<{ field: string; label: string; needs_action: boolean; hint: string }>;
  synced_at?: string;
  strengths?: Array<{ field: string; label: string; type: CompareRow["type"]; compared: number; total: number }>;
  my_check?: { state: "fresh" | "stale" | "unknown_age" | "error" | "none"; checked_at: string | null; age_days: number | null; max_age_days: number };
  has_competitor_data: boolean;
  mine_name?: string;
  sp_auto_syncing?: boolean;
}

interface Props {
  bizId: string;
  currentPlan: string;
  authToken: string | null;
}

// 확인하지 못한 값(null)은 0·✗ 가 아니라 "확인 전"으로 보여 준다
const UNKNOWN = <span className="text-gray-600 text-sm whitespace-nowrap">확인 전</span>;

function BoolCell({ value }: { value: boolean | null }) {
  if (value === null) return UNKNOWN;
  return value
    ? <CheckCircle2 className="w-5 h-5 text-green-700 mx-auto" />
    : <XCircle className="w-5 h-5 text-red-400 mx-auto" />;
}

function NumberCell({ value, isWeak }: { value: number | null; isWeak: boolean }) {
  if (value === null) return UNKNOWN;
  return (
    <span className={`font-semibold text-sm ${isWeak ? "text-red-700" : "text-gray-800"}`}>
      {value.toLocaleString()}
    </span>
  );
}

function RatingCell({ value, synced, isWeak, noDataText }: { value: number | null; synced?: boolean; isWeak: boolean; noDataText?: string }) {
  if (value === null) {
    if (noDataText) return <span className="text-gray-600 text-sm">{noDataText}</span>;
    if (synced) return UNKNOWN;
    return <span className="text-amber-700 text-sm font-medium">동기화 필요</span>;
  }
  return (
    <span className={`font-semibold text-sm ${isWeak ? "text-red-700" : "text-gray-800"} inline-flex items-center gap-1`}>
      <Star className="w-4 h-4 text-amber-400 fill-amber-400 shrink-0" aria-hidden="true" />{value.toFixed(1)}
    </span>
  );
}

export function PlaceCompareTable({ bizId, currentPlan, authToken: initialToken }: Props) {
  const [data, setData] = useState<PlaceCompareData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [token, setToken] = useState(initialToken);
  const [expanded, setExpanded] = useState(false);
  const [syncingIds, setSyncingIds] = useState<Record<string, boolean>>({});
  const autoFetched = useRef(false);

  // 토큰이 없으면 세션에서 가져오기
  useEffect(() => {
    if (!token) {
      getSafeSession()
        .then((session) => {
          if (session?.access_token) setToken(session.access_token);
        })
        .catch(() => {});
    }
  }, [token]);

  // 토큰이 준비되면 자동으로 데이터 로드 (버튼 클릭 없이도 표시)
  useEffect(() => {
    if (token && !autoFetched.current) {
      autoFetched.current = true;
      void fetchData();
    }
    // fetchData는 token을 클로저로 캡처하므로 token 의존성만 추가
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function fetchData(useToken?: string) {
    const t = useToken ?? token;
    if (!t) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${BACKEND}/api/report/place-compare/${bizId}`, {
        headers: { Authorization: `Bearer ${t}` },
        cache: "no-store",
      });
      // 401: 토큰 만료 → 세션 갱신 후 1회 재시도
      if (res.status === 401) {
        const fresh = await getSafeSession();
        if (fresh?.access_token && fresh.access_token !== t) {
          setToken(fresh.access_token);
          const retry = await fetch(`${BACKEND}/api/report/place-compare/${bizId}`, {
            headers: { Authorization: `Bearer ${fresh.access_token}` },
            cache: "no-store",
          });
          if (retry.ok) {
            setData(await retry.json());
            return;
          }
        }
        throw new Error("인증이 만료되었습니다. 페이지를 새로고침해 주세요.");
      }
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        const detail = (d as { detail?: unknown }).detail;
        const msg = typeof detail === "string"
          ? detail
          : res.status === 403
          ? "이 기능은 Basic 이상 플랜에서 사용할 수 있습니다."
          : `데이터 로드 실패 (${res.status})`;
        throw new Error(msg);
      }
      const json: PlaceCompareData = await res.json();
      setData(json);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "데이터를 불러오지 못했습니다.");
    } finally {
      setLoading(false);
    }
  }

  async function syncCompetitor(competitorId: string) {
    const t = token;
    if (!t || !competitorId) return;
    setSyncingIds(prev => ({ ...prev, [competitorId]: true }));
    try {
      const res = await fetch(`${BACKEND}/api/competitors/${competitorId}/sync-place`, {
        method: "POST",
        headers: { Authorization: `Bearer ${t}` },
      });
      if (res.ok) {
        await fetchData(t);
      } else if (res.status === 429) {
        setError("너무 자주 눌렀어요. 잠시 후 다시 시도해 주세요.");
      } else if (res.status === 503) {
        setError("지금 네이버 확인 요청이 몰려 있어요. 저장된 값은 그대로예요. 잠시 후 다시 시도해 주세요.");
      } else {
        setError("경쟁사 재동기화에 실패했습니다. 잠시 후 다시 시도해주세요.");
      }
    } catch {
      setError("경쟁사 재동기화에 실패했습니다. 잠시 후 다시 시도해주세요.");
    } finally {
      setSyncingIds(prev => ({ ...prev, [competitorId]: false }));
    }
  }

  const actionItems = data?.gaps?.filter((g) => g.needs_action) ?? [];

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
      {/* 헤더 */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 px-4 md:px-6 py-4 border-b border-gray-100">
        <div>
          <h2 className="text-base md:text-lg font-bold text-gray-900">스마트플레이스 경쟁사 비교</h2>
          <p className="text-sm text-gray-600 mt-0.5">항목별로 내 가게와 경쟁사를 1:1 비교합니다.</p>
        </div>
        <button
          onClick={() => void fetchData()}
          disabled={loading || !token}
          className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white font-semibold text-sm px-5 py-2.5 rounded-xl transition-colors shrink-0"
        >
          {loading ? (
            <><Loader2 className="w-4 h-4 animate-spin" /> 불러오는 중...</>
          ) : (
            <><RefreshCw className="w-4 h-4" /> 새로고침</>
          )}
        </button>
      </div>

      {/* 에러 */}
      {error && (
        <div className="px-4 md:px-6 py-4 flex items-start gap-2 text-sm text-red-700 bg-red-50 border-b border-red-100">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          {error}
        </div>
      )}

      {/* 내 가게 점검 결과를 쓰지 못한 이유 — 오래됐거나 시각을 모르면 소개글·소식·메뉴는 '확인 전'으로 표시한다 */}
      {data?.my_check && (data.my_check.state === "stale" || data.my_check.state === "unknown_age") && (
        <div className="px-4 md:px-6 py-3 text-sm text-amber-900 bg-amber-50 border-b border-amber-100 break-keep">
          {data.my_check.state === "stale" && data.my_check.checked_at
            ? <>내 가게 스마트플레이스를 마지막으로 점검한 지 <strong>{data.my_check.age_days}일</strong>({new Date(data.my_check.checked_at).toLocaleDateString("ko-KR", { month: "long", day: "numeric" })})이 지나, 소개글·소식·메뉴는 &lsquo;확인 전&rsquo;으로 표시해요. </>
            : <>내 가게 스마트플레이스를 언제 점검했는지 알 수 없어 소개글·소식·메뉴는 &lsquo;확인 전&rsquo;으로 표시해요. </>}
          <span className="text-amber-800">직접 체크해 둔 항목은 그대로 반영돼요. 설정에서 스마트플레이스를 다시 확인하면 갱신돼요.</span>
        </div>
      )}

      {/* 내 가게 스마트플레이스 자동 점검 중 안내 */}
      {data?.sp_auto_syncing && (
        <div className="px-4 md:px-6 py-3 flex items-start gap-2 text-sm text-blue-700 bg-blue-50 border-b border-blue-100">
          <Loader2 className="w-4 h-4 shrink-0 mt-0.5 animate-spin text-blue-600" />
          <span>내 가게 스마트플레이스 정보를 처음 가져오고 있습니다. 잠시 후 <strong>새로고침</strong>하면 소개글·메뉴 등록 여부가 정확히 표시됩니다.</span>
        </div>
      )}

      {/* 경쟁사 데이터 없음 안내 */}
      {data && !data.has_competitor_data && (
        <div className="px-4 md:px-6 py-6 text-center text-sm text-gray-600">
          <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto mb-2" />
          <p className="font-semibold text-gray-700 mb-1">경쟁사 플레이스 데이터가 아직 없습니다</p>
          <p>경쟁사 측정 후 자동으로 채워집니다. 대시보드에서 측정을 시작해 주세요.</p>
        </div>
      )}

      {/* Skeleton 로딩 */}
      {loading && !data && (
        <div className="px-4 md:px-6 py-6 space-y-3 animate-pulse">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-10 bg-gray-100 rounded-xl" />
          ))}
        </div>
      )}

      {/* 내 가게가 앞선 항목 — 확인된 경쟁사 값끼리만 비교한 결과 */}
      {data && data.has_competitor_data && (data.strengths?.length ?? 0) > 0 && (
        <div className="px-4 md:px-6 py-4 border-b border-emerald-100 bg-emerald-50">
          <h3 className="text-sm font-bold text-emerald-800 mb-2">내 가게가 앞선 항목</h3>
          <ul className="flex flex-col gap-1.5 md:flex-row md:flex-wrap md:gap-2">
            {data.strengths!.map((s) => (
              <li key={s.field} className="inline-flex items-start gap-1.5 text-sm text-emerald-900 md:rounded-lg md:border md:border-emerald-200 md:bg-white md:px-3 md:py-1.5">
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-green-700" aria-hidden="true" />
                <span className="break-keep">
                  <span className="font-semibold">{s.label}</span>{" "}
                  {s.type === "bool" ? "— 내 가게에는 있고, 일부 경쟁사에서는 확인되지 않았어요" : "— 확인된 경쟁사 평균보다 높아요"}
                  <span className="text-emerald-800"> (경쟁사 {s.total}곳 중 {s.compared}곳과 비교)</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* 비교 테이블 */}
      {data && data.has_competitor_data && data.rows.length > 0 && (() => {
        const ALL_COMPS = data.rows[0]?.competitors ?? [];
        const SHOW_LIMIT = 5;
        const visibleComps = expanded ? ALL_COMPS : ALL_COMPS.slice(0, SHOW_LIMIT);
        const hiddenCount = ALL_COMPS.length - SHOW_LIMIT;

        return (
          <>
          <div className="relative">
            <div className="overflow-x-auto" tabIndex={0}>
            <table className="w-full text-sm md:text-base">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-100">
                  <th className="text-left px-4 py-3 font-semibold text-gray-700 w-32 min-w-[110px]">항목</th>
                  <th className="text-center px-4 py-3 font-semibold text-blue-700 bg-blue-50 min-w-[90px]">내 가게</th>
                  {visibleComps.map((c) => (
                    <th key={c.name} className="text-center px-4 py-3 font-semibold text-gray-700 min-w-[120px]">
                      <div className="flex flex-col items-center gap-1">
                        <span className="leading-tight">{c.name}</span>
                        {c.id && (
                          <button
                            onClick={() => void syncCompetitor(c.id!)}
                            disabled={syncingIds[c.id]}
                            title="네이버 플레이스 데이터 다시 측정"
                            className="inline-flex items-center gap-1 text-sm text-gray-600 hover:text-blue-600 transition-colors disabled:opacity-50"
                          >
                            <RefreshCw className={`w-3 h-3 ${syncingIds[c.id] ? 'animate-spin text-blue-600' : ''}`} />
                            {syncingIds[c.id] ? '측정 중' : '다시 측정'}
                          </button>
                        )}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {data.rows.map((row) => {
                  const isBlogRow = row.field === "blog_mention_count";
                  const competitorMax = Math.max(
                    ...row.competitors.map((c) =>
                      typeof c.value === "number" ? c.value : c.value === true ? 1 : 0
                    ),
                    0
                  );
                  const myVal = typeof row.mine === "number" ? row.mine : row.mine === true ? 1 : 0;
                  const isWeak = row.needs_action && myVal < competitorMax;
                  const visibleCompCells = row.competitors.slice(0, expanded ? undefined : SHOW_LIMIT);

                  return (
                    <tr key={row.field} className={isWeak ? "bg-red-50" : "bg-white"}>
                      {/* 항목 레이블 */}
                      <td className="px-4 py-3 font-medium text-gray-700">
                        <div className="flex items-center gap-1.5">
                          {isWeak && <AlertTriangle className="w-3.5 h-3.5 text-red-400 shrink-0" />}
                          <span className="break-keep">{row.label}</span>
                        </div>
                        {isBlogRow && (
                          <span className="text-sm text-gray-600 mt-0.5 block leading-tight break-keep">
                            네이버 블로그 검색 결과 건수
                          </span>
                        )}
                        {isWeak && (
                          <span className="text-red-700 text-sm font-normal mt-0.5 block">개선 필요</span>
                        )}
                      </td>

                      {/* 내 가게 셀 */}
                      <td className="px-4 py-3 text-center bg-blue-50/30">
                        {isBlogRow ? (
                          <span className={`font-semibold text-sm ${isWeak ? "text-red-700" : "text-gray-800"}`}>
                            {row.mine !== null ? `${(row.mine as number).toLocaleString()}건` : "확인 전"}
                          </span>
                        ) : row.type === "bool" ? (
                          <div className="flex justify-center"><BoolCell value={row.mine as boolean | null} /></div>
                        ) : row.type === "rating" ? (
                          <RatingCell value={row.mine as number | null} isWeak={isWeak} noDataText="미입력" />
                        ) : (
                          <NumberCell value={row.mine as number | null} isWeak={isWeak} />
                        )}
                      </td>

                      {/* 경쟁사 셀 (visible 범위만) */}
                      {visibleCompCells.map((c) => (
                        <td key={c.name} className="px-4 py-3 text-center">
                          {isBlogRow ? (
                            <span className="font-semibold text-sm text-gray-800">
                              {c.value !== null ? `${(c.value as number).toLocaleString()}건` : "확인 전"}
                            </span>
                          ) : row.type === "bool" ? (
                            <div className="flex justify-center"><BoolCell value={c.value as boolean | null} /></div>
                          ) : row.type === "rating" ? (
                            <RatingCell value={c.value as number | null} synced={c.synced} isWeak={false} />
                          ) : (
                            <NumberCell value={c.value as number | null} isWeak={false} />
                          )}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            </div>
            {/* 모바일 스크롤 인디케이터 — md 이상에서는 숨김 */}
            <div className="pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l from-white to-transparent md:hidden" />
          </div>
          <p className="md:hidden text-center text-sm text-gray-600 py-1.5">← 좌우로 스와이프하세요</p>
          <p className="px-4 md:px-6 py-2 text-sm text-gray-600 break-keep">
            &lsquo;확인 전&rsquo;은 아직 가져오지 못한 값이에요. 없다는 뜻이 아니며, 평균과 &lsquo;개선 필요&rsquo; 판단에서 뺐어요.
          </p>

            {/* 블로그 언급 수 데이터 출처 안내 */}
            {data.rows.some((r) => r.field === "blog_mention_count") && (
              <div className="px-4 md:px-6 py-2.5 border-t border-gray-100 bg-gray-50">
                <p className="text-sm text-gray-600 leading-relaxed flex items-start gap-1.5">
                  <Lightbulb className="w-4 h-4 shrink-0 mt-0.5 text-gray-500" aria-hidden="true" /><span><strong className="text-gray-600">블로그 언급 수</strong>는 네이버 블로그 검색 상위 100건 중
                  제목·요약에 업체명이 나오고 같은 지역 글로 확인된 글 수입니다. 같은 이름의 다른 지역 글은 뺐고,
                  본문에만 이름이 나오는 글은 빠져 실제보다 적게 잡힐 수 있으니 경쟁사 간 상대 비교 용도로 활용하세요.</span>
                </p>
              </div>
            )}

            {/* 경쟁사 더 보기 / 접기 버튼 */}
            {hiddenCount > 0 && (
              <div className="px-4 md:px-6 py-2.5 border-t border-gray-100 bg-gray-50 flex justify-center">
                <button
                  onClick={() => setExpanded(!expanded)}
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-gray-600 hover:text-gray-800 transition-colors"
                >
                  {expanded ? (
                    <>
                      <ChevronUp className="w-4 h-4" />
                      접기
                    </>
                  ) : (
                    <>
                      <ChevronDown className="w-4 h-4" />
                      {hiddenCount}개 경쟁사 더 보기
                    </>
                  )}
                </button>
              </div>
            )}
          </>
        );
      })()}

      {/* 내 가게 평점 미입력 안내 */}
      {data && data.rows.some(r => r.type === "rating" && r.mine === null) && (
        <div className="px-4 md:px-6 py-3 border-t border-blue-100 bg-blue-50">
          <p className="text-sm text-blue-800">
            내 가게 평점이 <strong>미입력</strong>으로 표시됩니다. 측정을 시작하면 자동으로 수집되거나, <a href="/dashboard/settings" className="underline font-medium">사업장 설정</a>에서 직접 입력할 수 있습니다.
          </p>
        </div>
      )}

      {/* 평점 데이터 없음 안내 */}
      {data && data.has_competitor_data && !data.rows.some(r => r.type === "rating") && (
        <div className="px-4 md:px-6 py-3 border-t border-amber-100 bg-amber-50">
          <p className="text-sm text-amber-800">
            <strong>평균 평점 데이터가 없습니다.</strong> 각 경쟁사 카드에서 &quot;네이버 데이터 동기화&quot; 버튼을 눌러 실제 평점·리뷰 수를 가져오세요.
          </p>
        </div>
      )}

      {/* 지금 할 일 목록 */}
      {actionItems.length > 0 && (
        <div className="px-4 md:px-6 py-4 border-t border-gray-100 bg-amber-50">
          <h3 className="text-sm font-bold text-amber-800 mb-2">지금 할 일</h3>
          <ul className="space-y-2">
            {actionItems.map((item) => (
              <li key={item.field} className="flex items-start gap-2 text-sm text-amber-800">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
                <span>
                  <span className="font-semibold">[{item.label}]</span>{" "}
                  {item.hint}
                  {(item.field === "review_count" || item.field === "blog_mention_count") && (
                    <a
                      href="/guide"
                      className="ml-1.5 text-amber-700 underline underline-offset-2 hover:text-amber-900 font-semibold whitespace-nowrap"
                    >
                      → 가이드에서 리뷰 유도 문구 보기
                    </a>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* 동기화 시각 */}
      {data?.synced_at && (
        <div className="px-4 md:px-6 py-2 border-t border-gray-100 text-right">
          <span className="text-sm text-gray-600">
            마지막 동기화: {new Date(data.synced_at).toLocaleString("ko-KR")}
          </span>
        </div>
      )}

      {/* 초기 로딩 중 */}
      {!data && loading && (
        <div className="px-4 md:px-6 py-8 text-center text-sm text-gray-600">
          <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-blue-400" />
          <p>경쟁사 비교 데이터를 불러오고 있습니다...</p>
        </div>
      )}
    </div>
  );
}
