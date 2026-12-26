import { setRequestLocale } from "next-intl/server";
import { InventoryWorkspace } from "@/components/inventory/inventory-workspace";

export default async function InventoryPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <InventoryWorkspace />;
}
