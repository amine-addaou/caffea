"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { importPosSalesCsv, type BranchData, type PosSalesImportReport } from "@/lib/api";
import { apiErrorText } from "@/lib/ui-text";

export function PosSalesImport({
  branches,
  onImported,
}: {
  branches: BranchData[];
  onImported: () => void;
}) {
  const t = useTranslations("operations.posImport");
  const tx = useTranslations("ui");
  const activeBranches = branches.filter((branch) => branch.is_active);
  const [selectedBranch, setSelectedBranch] = React.useState("");
  const branchId = selectedBranch || activeBranches[0]?.id || "";
  const [register, setRegister] = React.useState("");
  const [file, setFile] = React.useState<File | null>(null);
  const [report, setReport] = React.useState<PosSalesImportReport | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const resetPreview = () => {
    setReport(null);
    setError(null);
  };

  async function submit(dryRun: boolean) {
    if (!file || !branchId || !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(register.trim())) return;
    setBusy(true);
    setError(null);
    try {
      const result = await importPosSalesCsv(file, branchId, register.trim(), dryRun);
      setReport(result);
      if (result.imported > 0) onImported();
    } catch (cause) {
      setReport(null);
      setError(apiErrorText(cause, tx, t("failure")));
    } finally {
      setBusy(false);
    }
  }

  if (!activeBranches.length) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={(event) => { event.preventDefault(); void submit(true); }}>
          <fieldset disabled={busy} className="grid gap-3 md:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>{t("branch")}</span>
              <select
                value={branchId}
                className="h-10 w-full rounded-xl border border-input bg-background px-3"
                onChange={(event) => { setSelectedBranch(event.target.value); resetPreview(); }}
              >
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>{branch.name}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span>{t("register")}</span>
              <Input
                value={register}
                onChange={(event) => { setRegister(event.target.value); resetPreview(); }}
                placeholder="caisse-01"
                maxLength={64}
                pattern="[a-zA-Z0-9][a-zA-Z0-9_\-]{0,63}"
                required
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>{t("file")}</span>
              <Input
                type="file" accept=".csv,text/csv" required
                onChange={(event) => { setFile(event.target.files?.[0] ?? null); resetPreview(); }}
              />
            </label>
          </fieldset>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button type="submit" variant="secondary" disabled={busy || !file || !register.trim()}>
              {t("preview")}
            </Button>
            {report?.dry_run && report.ready > 0 ? (
              <Button type="button" disabled={busy} onClick={() => void submit(false)}>
                {t("importReady", { count: report.ready })}
              </Button>
            ) : null}
            <a href="/templates/pos-sales.csv" download className="text-sm underline">
              {t("template")}
            </a>
          </div>
        </form>
        {busy ? <p role="status" className="text-sm">{t("working")}</p> : null}
        {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
        {report ? (
          <div className="space-y-2 text-sm">
            <p role="status">
              {t(report.dry_run ? "previewResult" : "importResult", {
                count: report.dry_run ? report.ready : report.imported,
                duplicates: report.duplicates,
                rejected: report.rejected,
              })}
            </p>
            {report.errors.length > 0 ? (
              <ul className="max-h-48 list-disc space-y-1 overflow-auto ps-5">
                {report.errors.map(({ row, sale_id, detail }, index) => (
                  <li key={`${row}:${sale_id}:${index}`}>
                    {t("rowError", { row, sale: sale_id, detail })}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
