import { createClient } from "@/lib/supabase/server";
import { redirect } from "next/navigation";
import AdminStoriesClient from "./AdminStoriesClient";

const ADMIN_EMAILS = (process.env.ADMIN_EMAILS ?? "")
  .split(",")
  .map((e) => e.trim())
  .filter(Boolean);

// 관리자가 아니면 화면 틀을 보여 주지 않고 /admin(→ 로그인/대시보드)으로 보낸다.
// 쓰기는 이미 /api/admin-proxy가 서버에서 막는다 — 이 검사는 안내용이다.
export default async function AdminStoriesPage() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user?.email || !ADMIN_EMAILS.includes(user.email)) {
    redirect("/admin");
  }

  return <AdminStoriesClient />;
}
