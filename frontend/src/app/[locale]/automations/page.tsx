import { setRequestLocale } from "next-intl/server";
import { AutomationsWorkspace } from "@/components/automations/automations-workspace";

export default async function AutomationsPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <AutomationsWorkspace />;
}
