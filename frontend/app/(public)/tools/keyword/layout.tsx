import type { Metadata } from "next";
import { pageOpenGraph } from "@/lib/seoMeta";

export const metadata: Metadata = {
  title: "무료 키워드 생성기 | AEOlab",
  description: "무료 회원가입 후 가게 이름과 업종을 입력하면 AI가 검색에 쓸 키워드를 추천합니다.",
  alternates: { canonical: "/tools/keyword" },
  openGraph: pageOpenGraph({ title: "무료 키워드 생성기 | AEOlab", description: "무료 회원가입 후 가게 이름과 업종을 입력하면 AI가 검색에 쓸 키워드를 추천합니다.", path: "/tools/keyword" }),
};

export default function KeywordToolLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
