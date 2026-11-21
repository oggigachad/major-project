import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { DashboardProvider } from "@/components/dashboard/context";
import { Shell } from "@/components/dashboard/shell";
import { ACCESS_COOKIE, REFRESH_COOKIE, verifyAccessToken } from "@/lib/jwt";

export const metadata: Metadata = {
  title: "Dashboard",
  description: "Your AI recruiting cockpit — candidates, jobs, assessments and interviews at a glance.",
  robots: { index: false, follow: false },
};

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const cookieStore = await cookies();
  const token = cookieStore.get(ACCESS_COOKIE)?.value;
  const payload = token ? await verifyAccessToken(token) : null;
  const hasRefresh = Boolean(cookieStore.get(REFRESH_COOKIE)?.value);
  if (!payload && !hasRefresh) redirect("/login");

  return (
    <DashboardProvider>
      <Shell>{children}</Shell>
    </DashboardProvider>
  );
}
