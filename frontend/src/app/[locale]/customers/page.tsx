import { setRequestLocale } from "next-intl/server";
import { CustomersWorkspace } from "@/components/customers/customers-workspace";

export default async function CustomersPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <CustomersWorkspace />;
}
