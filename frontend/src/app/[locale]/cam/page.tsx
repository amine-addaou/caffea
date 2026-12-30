import { Suspense } from "react";
import { setRequestLocale } from "next-intl/server";
import { PhoneCameraNode } from "@/components/vision/phone-camera-node";

export default async function PhoneCameraPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#120B08]" />}>
      <PhoneCameraNode />
    </Suspense>
  );
}
