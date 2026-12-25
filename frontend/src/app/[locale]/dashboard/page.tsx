import { setRequestLocale } from "next-intl/server";
import { OwnerDashboardShell } from "@/components/dashboard/owner-dashboard-shell";

export default async function DashboardPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <OwnerDashboardShell />;
}
