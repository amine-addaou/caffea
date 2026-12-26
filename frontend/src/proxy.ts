import { NextResponse, type NextRequest } from "next/server";
import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";

const handleI18nRouting = createMiddleware(routing);

const PROTECTED_SEGMENTS: ReadonlySet<string> = new Set([
  "dashboard",
  "profile",
  "onboarding",
  "employees",
  "operations",
  "inventory",
  "workforce",
  "equipment",
  "analytics",
  "assistant",
  "automations",
  "customers",
  "vision",
  "billing",
  "supplier-portal",
]);

const LOCALES: ReadonlySet<string> = new Set(routing.locales);

export default function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const parts = pathname.split("/").filter(Boolean);
  const first = parts[0] ?? "";
  const hasLocale = LOCALES.has(first);
  const locale = hasLocale ? first : routing.defaultLocale;
  const section = hasLocale ? (parts[1] ?? "") : first;

  // Retire internal design-system route from public navigation
  if (section === "design-system") {
    return NextResponse.redirect(new URL(`/${locale}`, request.url));
  }

  // Strictly block unauthenticated access to every private workspace
  if (PROTECTED_SEGMENTS.has(section)) {
    const sessionCookie = request.cookies.get("aci_session")?.value;
    if (!sessionCookie) {
      const loginUrl = new URL(`/${locale}/login`, request.url);
      loginUrl.searchParams.set("next", pathname);
      return NextResponse.redirect(loginUrl);
    }
  }

  return handleI18nRouting(request);
}

export const config = {
  matcher: ["/((?!api|trpc|_next|_vercel|.*\\..*).*)"],
};
