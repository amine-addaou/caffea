import { setRequestLocale } from "next-intl/server";
import { EditorialLanding } from "@/components/marketing/editorial-landing";

export default async function HomePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <EditorialLanding />;
}
