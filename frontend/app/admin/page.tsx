import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import { AdminDashboard } from "./AdminDashboard";

const ADMIN_EMAILS = (process.env.ADMIN_EMAILS ?? "")
  .split(",")
  .map((e) => e.trim())
  .filter(Boolean);

export default async function AdminPage() {
  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();

  // 빈 화면 대신 이동: 로그아웃 상태는 로그인으로, 관리자가 아닌 계정은 대시보드로
  // (관리자 페이지 존재 여부를 따로 알리지 않는다).
  if (!user) redirect("/login");
  const isAdmin = !!(user.email && ADMIN_EMAILS.includes(user.email));
  if (!isAdmin) redirect("/dashboard");

  return <AdminDashboard />;
}
