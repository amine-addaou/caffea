import { setRequestLocale } from "next-intl/server";
import { InvitationAcceptView } from "@/components/employees/invitation-accept-view";

export default async function InvitationAcceptPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <InvitationAcceptView />;
}
