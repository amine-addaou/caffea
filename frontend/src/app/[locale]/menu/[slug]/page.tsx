import { Suspense } from "react";
import { setRequestLocale } from "next-intl/server";
import { PublicDigitalMenu } from "@/components/operations/public-digital-menu";

export default async function PublicMenuPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<div className="min-h-screen bg-background" />}>
      <PublicDigitalMenu slug={slug} />
    </Suspense>
  );
}
