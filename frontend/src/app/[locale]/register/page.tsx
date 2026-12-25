import { setRequestLocale } from "next-intl/server";
import { RegisterView } from "@/components/auth/register-view";

export default async function RegisterPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <RegisterView />;
}
