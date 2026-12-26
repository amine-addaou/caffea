import { setRequestLocale } from "next-intl/server";
import { VisionWorkspace } from "@/components/vision/vision-workspace";

export default async function VisionPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <VisionWorkspace />;
}
