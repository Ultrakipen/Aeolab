import TrackedCTA from "@/components/analytics/TrackedCTA";

/** 정보 화면(계산기·상권·지원사업)에서 무료 진단으로 이어지는 안내. location 은 클릭 기록의 구분값(영문·숫자·_-/). */
export default function ContentTrialCTA({ location, title }: { location: string; title?: string }) {
  return (
    <aside aria-label="내 가게 무료 확인" className="rounded-xl border border-blue-200 bg-blue-50 p-5 md:flex md:items-center md:justify-between md:gap-6 md:p-6">
      <div>
        <p className="break-keep text-base font-bold text-gray-900 md:text-lg">
          {title ?? "내 가게는 AI 검색에 나올 준비가 됐을까요?"}
        </p>
        <p className="mt-1 break-keep text-sm leading-relaxed text-gray-700">
          가게를 운영 중이라면 동네와 가게 이름으로 네이버 검색·ChatGPT·구글 지도에서 내 가게가 나오는지 확인해 보세요. 무료이고 가입 없이 할 수 있어요.
        </p>
      </div>
      <TrackedCTA
        href="/trial"
        location={location}
        label="trial_start"
        className="mt-3 inline-flex min-h-[48px] w-full shrink-0 items-center justify-center whitespace-nowrap rounded-lg bg-blue-600 px-5 text-base font-semibold text-white hover:bg-blue-700 md:mt-0 md:w-auto"
      >
        무료로 내 가게 확인하기
      </TrackedCTA>
    </aside>
  );
}
