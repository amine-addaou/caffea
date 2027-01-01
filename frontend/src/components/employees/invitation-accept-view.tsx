"use client";

import { useTranslations } from "next-intl";
import * as React from "react";
import { CheckCircle2, KeyRound } from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { acceptInvitation } from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";

export function InvitationAcceptView() {
  const tx = useTranslations("ui");
  const router = useRouter();
  const [token, setToken] = React.useState("");
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [acceptedRole, setAcceptedRole] = React.useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await acceptInvitation(token);
      setAcceptedRole(res.role_slug);
    } catch (err) {
      setError(
        apiErrorText(err, tx, tx("signInWithTheInvitedEmail"))
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col">
      <header className="border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-5">
          <Link href="/">
            <BrandLogo size="sm" title="CAFFÉA" />
          </Link>
          <div className="flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-md flex-1 items-center px-5 py-12">
        <Card className="w-full">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>{tx("acceptCafeInvitation")}</span>
            </CardTitle>
            <CardDescription>
              {tx("signInWithYourInvitedEmail")}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {error ? (
              <div
                role="alert"
                className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
              >
                {error}
              </div>
            ) : null}

            {acceptedRole ? (
              <div className="rounded-xl border border-sage/40 bg-sage/10 p-4 space-y-3">
                <p className="flex items-center gap-2 text-sm font-semibold text-sage">
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>{tx("invitationAcceptedRole")} {acceptedRole})</span>
                </p>
                <Button variant="primary" className="w-full" onClick={() => router.push("/dashboard")}>
                  {tx("openWorkspace")}
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <Input
                  label={tx("singleUseInvitationToken")}
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
                <Button type="submit" variant="gold" disabled={loading} className="w-full">
                  {tx("acceptInvitation")}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
