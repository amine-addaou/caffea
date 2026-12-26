import { setRequestLocale } from "next-intl/server";
import { AIAssistantWorkspace } from "@/components/ai/ai-assistant-workspace";

export default async function AssistantPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <AIAssistantWorkspace />;
}
