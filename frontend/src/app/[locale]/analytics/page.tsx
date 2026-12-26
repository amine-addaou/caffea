import { setRequestLocale } from "next-intl/server";
import { AnalyticsWorkspace } from "@/components/analytics/analytics-workspace";

export default async function AnalyticsPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <AnalyticsWorkspace />;
}
