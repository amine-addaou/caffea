import { setRequestLocale } from "next-intl/server";
import { BillingWorkspace } from "@/components/billing/billing-workspace";

export default async function BillingPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <BillingWorkspace />;
}
