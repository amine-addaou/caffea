import { setRequestLocale } from "next-intl/server";
import { DesignSystemGallery } from "@/components/design-system/design-system-gallery";

export default async function DesignSystemPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <DesignSystemGallery />;
}
