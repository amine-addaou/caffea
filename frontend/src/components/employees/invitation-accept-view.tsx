"use client";

import * as React from "react";
import { CheckCircle2, Coffee, KeyRound } from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { acceptInvitation, ApiClientError } from "@/lib/api";

export function InvitationAcceptView() {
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
        err instanceof ApiClientError
          ? err.detail
          : "Sign in with the invited email address before accepting."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col">
      <header className="border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-5">
          <Link href="/" className="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest">
            <Coffee className="h-4 w-4 text-brass" aria-hidden="true" />
            <span>AI CAFÉ INTELLIGENCE</span>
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
              <span>Accept Café Invitation</span>
            </CardTitle>
            <CardDescription>
              Sign in with your invited email address, then submit your single-use token.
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
                  <span>Invitation accepted (role: {acceptedRole})</span>
                </p>
                <Button variant="primary" className="w-full" onClick={() => router.push("/dashboard")}>
                  Open Workspace
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <Input
                  label="Single-use invitation token"
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
                <Button type="submit" variant="gold" disabled={loading} className="w-full">
                  Accept Invitation
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
