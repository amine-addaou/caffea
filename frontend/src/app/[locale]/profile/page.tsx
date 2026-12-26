import { setRequestLocale } from "next-intl/server";
import { OwnerProfileWorkspace } from "@/components/profile/owner-profile-workspace";

export default async function ProfilePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <OwnerProfileWorkspace />;
}
