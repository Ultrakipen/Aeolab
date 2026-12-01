import Link from "next/link";
import { SiteFooter } from "@/components/common/SiteFooter";

export const metadata = {
  title: "개인정보처리방침 | AEOlab",
  description: "AEOlab 개인정보처리방침",
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
  return (
    <main className="min-h-screen bg-white py-8 px-4">
      <div className="max-w-3xl mx-auto">
        {/* 상단 네비게이션 */}
        <Link
          href="/"
          className="inline-flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800 mb-6"
        >
          ← 돌아가기
        </Link>

        <h1 className="text-2xl md:text-3xl font-bold text-gray-900 mb-2">
          개인정보처리방침
        </h1>
        <p className="text-sm text-gray-600 mb-8">시행일: 2026년 4월 1일</p>

        <div className="prose prose-gray max-w-none space-y-8 text-sm md:text-base leading-relaxed text-gray-700">

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">1. 개인정보의 처리 목적</h2>
            <p className="mb-2">AEOlab(이하 &ldquo;회사&rdquo;)은 다음의 목적을 위하여 개인정보를 처리합니다.</p>
            <ul className="list-disc pl-5 space-y-2">
              <li>회원 가입 및 관리: 회원 식별, 서비스 이용 관리, 본인 확인</li>
              <li>서비스 제공: AI 검색 노출 분석, 경쟁사 비교, 개선 가이드 생성</li>
              <li>결제 처리: 구독 요금 청구 및 자동결제 관리</li>
              <li>알림 발송: 스캔 결과 알림, 구독 만료 안내 등 카카오 알림톡 발송</li>
              <li>고객 지원: 문의 응대 및 불편 사항 처리</li>
              <li>서비스 개선: 이용 현황 분석 및 서비스 품질 향상</li>
              <li>통계 분석 및 공개 리포트: 개인을 특정할 수 없도록 익명화·집계된 AI 검색 노출 통계를 업종별·지역별 공개 인덱스 리포트 형태로 활용 (5건 미만 집계 단위는 공개하지 않음)</li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">2. 처리하는 개인정보의 항목</h2>
            <div className="space-y-4">
              <div>
                <p className="font-medium text-gray-800 mb-1">필수 항목</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>이메일 주소 (로그인 ID)</li>
                  <li>사업장명, 사업 카테고리, 운영 지역</li>
                </ul>
              </div>
              <div>
                <p className="font-medium text-gray-800 mb-1">선택 항목</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>전화번호 (카카오 알림톡 수신용)</li>
                  <li>사업장 웹사이트 URL</li>
                  <li>Google Place ID, 카카오 Place ID</li>
                  <li>사업자등록번호 (세금계산서 발행 요청 시 사용)</li>
                </ul>
              </div>
              <div>
                <p className="font-medium text-gray-800 mb-1">문의 게시판 작성 시 (비회원 포함)</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>필수: 이름, 비밀번호 (단방향 암호화하여 저장하며 복구할 수 없음), 작성 내용</li>
                  <li>선택: 이메일 주소 (답변 등록 알림 발송용, 목록에 공개되지 않음)</li>
                  <li>자동: IP 주소 (스팸 방지용, 해시 처리 후 저장)</li>
                  <li>제목과 마스킹된 이름(예: 홍*동)은 게시판 목록에 공개되며, 내용·답변은 비밀번호를 아는 사람만 열람할 수 있습니다.</li>
                </ul>
              </div>
              <div>
                <p className="font-medium text-gray-800 mb-1">자동 수집 항목</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>서비스 이용 기록, 접속 로그</li>
                  <li>IP 주소 (무료 체험 스캔 횟수 제한용, 해시 처리 후 저장)</li>
                  <li>방문 통계 (회사가 직접 수집): 브라우저에 저장하는 임의의 익명 방문자 번호, 접속 시각, 본 화면 주소(주소의 검색어·식별번호는 제거), 들어오기 전 사이트의 도메인, 광고·공유 링크의 구분값(utm), 브라우저·운영체제·기기 종류, 로그인 여부, 접속 국가(확인되는 경우), 화면에서 한 행동(무료 체험 시작·결과 확인, 가입 신청, 결제 완료 화면, 버튼·탭 선택, 스크롤 정도, 무료 체험 입력 단계(가게 검색·선택 등을 어디까지 했는지), 무료 체험 링크를 누른 위치 등 정해진 항목과 그 구분값. 검색어와 입력한 내용은 제외), 화면을 본 시간. 이 통계에는 IP 주소·이메일·회원 식별번호를 저장하지 않습니다. IP 주소는 과도한 요청을 막기 위해 일시적으로만 확인합니다. 브라우저의 사이트 저장 데이터를 삭제하면 익명 방문자 번호가 지워집니다.</li>
                  <li>결제 수단 정보 (마스킹된 카드번호 일부·카드사 정보를 자사 DB에 보관; 전체 카드번호는 수집하지 않으며, 빌링키는 크렙에 위탁 저장)</li>
                  <li>부정 이용 방지용 비식별 값: 첫 달 할인 또는 가입 후 무료 체험을 이용하신 경우, 이용 사업장 식별번호(네이버·카카오 플레이스 번호, 사업자등록번호)와 이메일 주소, 입력하신 연락처(알림 수신 번호·사업장 전화)를 원문으로 복원할 수 없는 값(해시)으로 바꿔 보관합니다. 원문은 보관하지 않으며, 첫 달 할인·무료 체험의 중복 이용을 막는 용도 외에는 사용하지 않습니다.</li>
                  <li>쿠키 및 유사 기술 (Google Analytics 4를 통한 방문·이용 통계 분석 목적). 쿠키 저장을 거부하려면 웹 브라우저 설정에서 쿠키 저장을 거부할 수 있으며, 이 경우 일부 서비스 이용에 어려움이 있을 수 있습니다.</li>
                </ul>
              </div>
            </div>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">3. 개인정보의 처리 및 보유 기간</h2>
            <ul className="list-disc pl-5 space-y-2">
              <li>회원 정보: 회원 탈퇴 시 즉시 파기 (단, 법령상 보존 의무가 있는 결제 정보와 아래 부정 이용 방지용 비식별 값은 제외)</li>
              <li>결제 정보: 관련 법령에 따라 5년 보관 (전자상거래법)</li>
              <li>스캔 결과 및 분석 데이터: 회원 탈퇴 시 즉시 파기</li>
              <li>로그인 기록: 3개월</li>
              <li>방문 통계: 수집일로부터 90일 보관 후 삭제</li>
              <li>문의 게시판 글(이름·이메일·내용·답변): 작성자가 직접 삭제하거나 삭제를 요청하는 즉시 파기하며, 그 외에는 작성일로부터 1년 보관 후 파기</li>
              <li>IP 해시·이메일 (무료 체험): 개인 식별 없이 서비스 통계·업종 벤치마크 산정 목적으로 보유</li>
              <li>부정 이용 방지용 비식별 값(해시): 이용일로부터 12개월 보관(회원 탈퇴 후에도 보관)하며, 기간이 지나면 지체 없이 파기합니다. 첫 달 할인·무료 체험의 중복 이용 방지 목적에 한해 사용합니다.</li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">4. 개인정보의 제3자 제공</h2>
            <p className="mb-2">회사는 원칙적으로 이용자의 개인정보를 외부에 제공하지 않습니다. 다만, 다음의 경우는 예외입니다.</p>
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="w-full text-sm border-collapse border border-gray-200 min-w-[400px]">
                <thead>
                  <tr className="bg-gray-50">
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">제공받는 자</th>
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">제공 목적</th>
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">제공 항목</th>
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">보유 기간</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">카카오</td>
                    <td className="border border-gray-200 px-3 py-2">알림톡 발송</td>
                    <td className="border border-gray-200 px-3 py-2">전화번호</td>
                    <td className="border border-gray-200 px-3 py-2">발송 후 즉시 삭제</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="border border-gray-200 px-3 py-2">크렙</td>
                    <td className="border border-gray-200 px-3 py-2">결제 처리</td>
                    <td className="border border-gray-200 px-3 py-2">이메일, 결제 정보</td>
                    <td className="border border-gray-200 px-3 py-2">5년 (법령 의거)</td>
                  </tr>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">Resend</td>
                    <td className="border border-gray-200 px-3 py-2">이메일 발송 (무료 체험 결과 요약 등)</td>
                    <td className="border border-gray-200 px-3 py-2">이메일 주소</td>
                    <td className="border border-gray-200 px-3 py-2">무료 체험 데이터와 함께 보유 (제3항 참조)</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">5. 개인정보 처리 위탁</h2>
            <p className="mb-2">회사는 서비스 제공을 위해 다음과 같이 개인정보 처리 업무를 위탁합니다.</p>
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="w-full text-sm border-collapse border border-gray-200 min-w-[400px]">
                <thead>
                  <tr className="bg-gray-50">
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">수탁 업체</th>
                    <th className="border border-gray-200 px-3 py-2 text-left font-medium">위탁 업무</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">Supabase Inc.</td>
                    <td className="border border-gray-200 px-3 py-2">데이터베이스 저장 및 인증 관리</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="border border-gray-200 px-3 py-2">iwinv (아이윈브이)</td>
                    <td className="border border-gray-200 px-3 py-2">서버 호스팅</td>
                  </tr>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">크렙</td>
                    <td className="border border-gray-200 px-3 py-2">결제 처리 및 빌링키 관리</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="border border-gray-200 px-3 py-2">Sentry (Functional Software, Inc.)</td>
                    <td className="border border-gray-200 px-3 py-2">서비스 오류 모니터링 (오류 발생 시 코드 실행 정보 수집, 개인 식별정보는 수집하지 않도록 설정)</td>
                  </tr>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">Anthropic, PBC</td>
                    <td className="border border-gray-200 px-3 py-2">AI 문장 생성 (개선 가이드·소개글·FAQ·리뷰 답변·위기 대응·AI 어시스턴트). 이용자가 등록·입력한 사업장 정보와 입력 문장(붙여 넣은 고객 리뷰 포함)이 전송됩니다.</td>
                  </tr>
                  <tr className="bg-gray-50">
                    <td className="border border-gray-200 px-3 py-2">OpenAI, L.L.C.</td>
                    <td className="border border-gray-200 px-3 py-2">AI 검색 노출 측정 (검색어 전송)</td>
                  </tr>
                  <tr>
                    <td className="border border-gray-200 px-3 py-2">Google LLC</td>
                    <td className="border border-gray-200 px-3 py-2">AI 검색 노출 측정 (검색어·가게명 전송, 전화번호·이메일 등 연락처는 제거 후 전송)</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-sm">
              Anthropic·OpenAI·Google은 해외 사업자이며, 위 AI 처리 업무를 위해 정보가 국외로 전송되어 처리될 수 있습니다.
              이용자가 AI 기능에 입력하는 내용에 타인(고객 등)의 이름·연락처 등 개인정보를 포함하지 않도록 해 주시기 바랍니다.
              이전 항목·이전받는 자·이전 국가·보유 기간 등 세부 사항은 문의 시 안내해 드립니다.
            </p>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">6. 정보주체의 권리·의무 및 행사 방법</h2>
            <p className="mb-2">이용자는 언제든지 다음의 권리를 행사할 수 있습니다.</p>
            <ul className="list-disc pl-5 space-y-2">
              <li><strong>열람 요청:</strong> 본인의 개인정보 처리 현황 확인</li>
              <li><strong>수정 요청:</strong> 부정확한 개인정보의 정정</li>
              <li><strong>삭제 요청:</strong> 개인정보의 삭제 (단, 법령에 따른 보존 의무가 있는 경우 제외)</li>
              <li><strong>처리 정지 요청:</strong> 개인정보 처리의 일시 정지</li>
            </ul>
            <p className="mt-3">
              권리 행사는 서비스 내 &ldquo;설정&rdquo; 페이지에서 직접 하시거나,{" "}
              <a href="mailto:support@aeolab.co.kr" className="text-blue-600 underline">support@aeolab.co.kr</a>으로
              이메일 요청 시 10일 이내 처리합니다.
            </p>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">7. 개인정보의 파기</h2>
            <p className="mb-2">회사는 개인정보 보유 기간이 경과하거나 처리 목적이 달성된 경우 지체 없이 파기합니다.</p>
            <ul className="list-disc pl-5 space-y-2">
              <li><strong>전자적 파일:</strong> 복원 불가능한 방법으로 영구 삭제</li>
              <li><strong>서면 자료:</strong> 분쇄 또는 소각</li>
            </ul>
            <p className="mt-2">
              회원 탈퇴 즉시 모든 개인정보 및 서비스 데이터가 삭제됩니다.
              단, 법령에 따른 의무 보존 기간이 있는 결제 정보(전자상거래법 5년)는 해당 기간 동안 분리 보관 후 파기됩니다.
            </p>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">8. 개인정보 보호책임자</h2>
            <div className="bg-gray-50 rounded-lg p-4 space-y-1">
              <p><strong>성명:</strong> 김봉후</p>
              <p><strong>이메일:</strong> <a href="mailto:support@aeolab.co.kr" className="text-blue-600 underline">support@aeolab.co.kr</a></p>
              <p className="text-sm text-gray-600 mt-2">
                개인정보 처리에 관한 문의, 불만, 피해 구제 등은 위 연락처로 문의해 주시기 바랍니다.
              </p>
            </div>
            <p className="mt-3 text-sm">
              또한 개인정보 침해 신고 및 상담은 아래 기관에 문의하실 수 있습니다.
            </p>
            <ul className="list-disc pl-5 mt-1 space-y-1 text-sm">
              <li>개인정보분쟁조정위원회: www.kopico.go.kr (1833-6972)</li>
              <li>개인정보침해신고센터: privacy.kisa.or.kr (118)</li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg md:text-xl font-semibold text-gray-900 mb-3">9. 개인정보처리방침 변경</h2>
            <p>
              이 개인정보처리방침은 2026년 4월 1일부터 시행됩니다.
              내용 추가·삭제 또는 수정이 있을 경우에는 변경사항 시행 최소 7일 전 서비스 공지사항을 통해 고지합니다.
            </p>
            <p className="mt-2">
              제5항의 AI 처리 업체(Anthropic·OpenAI·Google) 및 국외 전송 안내는 2026년 11월 2일부터 시행됩니다.
              다만 2026년 11월 2일 이전에 가입한 이용자에게는 변경 공지(2026년 11월 1일)로부터 7일이 지난 2026년 11월 8일부터 적용됩니다.
            </p>
            <p className="mt-2">
              제2항·제3항의 부정 이용 방지용 비식별 값(해시) 보관은 2026년 11월 10일부터 시행됩니다.
            </p>
            <p className="mt-2">
              제2항·제3항의 방문 통계 수집은 2026년 11월 28일부터 시행됩니다. 방문 통계 중 화면에서 한 행동과 화면을 본 시간은 2026년 11월 29일부터 수집합니다.
              무료 체험 입력 단계와 체험 링크를 누른 위치는 2026년 12월 1일부터 수집합니다.
              방문 통계의 서버 내부 백업 사본도 제3항의 보관 기간을 넘기지 않고 삭제합니다.
            </p>
          </section>

        </div>
      </div>
      <SiteFooter />
    </main>
  );
}
