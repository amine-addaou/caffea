import { Suspense } from "react";
import { setRequestLocale } from "next-intl/server";
import { SupplierPortalView } from "@/components/inventory/supplier-portal-view";

export default async function SupplierPortalPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<div className="min-h-screen bg-background" />}>
      <SupplierPortalView />
    </Suspense>
  );
}
