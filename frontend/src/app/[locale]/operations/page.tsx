import { setRequestLocale } from "next-intl/server";
import { OperationsWorkspace } from "@/components/operations/operations-workspace";

export default async function OperationsPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <OperationsWorkspace />;
}
