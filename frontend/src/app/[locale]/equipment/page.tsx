import { setRequestLocale } from "next-intl/server";
import { WorkforceEquipmentWorkspace } from "@/components/workforce/workforce-equipment-workspace";

export default async function EquipmentPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <WorkforceEquipmentWorkspace initialTab="equipment" />;
}
