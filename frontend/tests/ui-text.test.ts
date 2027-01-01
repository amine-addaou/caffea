import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ApiClientError } from "@/lib/api";
import {
  apiErrorText,
  cafeStatusText,
  labelText,
  presetText,
  serverText,
  type UiTranslator,
} from "@/lib/ui-text";
import ar from "../messages/ar.json";
import ary from "../messages/ary.json";
import en from "../messages/en.json";
import fr from "../messages/fr.json";

const dictionaries = { fr: fr.ui, en: en.ui, ar: ar.ui, ary: ary.ui } as Record<
  string,
  Record<string, string>
>;

function translator(locale: string): UiTranslator {
  const messages = dictionaries[locale] ?? {};
  return Object.assign(
    (key: string, values: Record<string, string> = {}) =>
      (messages[key] ?? `missing:${key}`).replace(/\{(\w+)\}/g, (_, name) => values[name] ?? ""),
    {
      has: (key: string) => key in messages,
    }
  );
}

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    return /\.tsx?$/.test(name) ? [readFileSync(path, "utf8")] : [];
  });
}

describe("screen text", () => {
  it("has every key used by the screens, with the same variables in each language", () => {
    const used = sources("src").flatMap((text) =>
      [...text.matchAll(/\btx\(\s*"([^"]+)"/g)].map((match) => match[1] ?? "")
    );
    expect(used.length).toBeGreaterThan(1000);
    const variables = (text = "") => (text.match(/\{\w+\}/g) ?? []).sort().join();
    for (const messages of Object.values(dictionaries)) {
      expect(used.filter((key) => !messages[key])).toEqual([]);
      for (const key of Object.keys(dictionaries.fr ?? {})) {
        expect(variables(messages[key]), key).toBe(variables(dictionaries.fr?.[key]));
      }
    }
  });

  it("translates known server errors and keeps the server text for the others", () => {
    const known = new ApiClientError(409, { code: "table_already_reserved", detail: "raw" });
    const texts = Object.keys(dictionaries).map((l) => apiErrorText(known, translator(l), "x"));
    expect(new Set(texts).size).toBe(4);
    expect(texts.join()).not.toMatch(/raw|missing:/);

    const other = new ApiClientError(409, { code: "something_new", detail: "Server text" });
    expect(apiErrorText(other, translator("en"), "x")).toBe("Server text");
    expect(apiErrorText(new Error("network"), translator("en"), "Fallback")).toBe("Fallback");
  });

  it("translates labels but leaves brand names and custom values alone", () => {
    expect(presetText(translator("en"), "Serveur")).toBe("Waiter");
    expect(presetText(translator("en"), "Jardin")).toBe("Jardin");
    expect(labelText(translator("en"), "Loyverse POS")).toBe("Loyverse POS");
  });

  it("translates the sentences the server writes in one language", () => {
    const tx = translator("en");
    expect(serverText(tx, "Stock bas — Lait")).toBe("Low stock — Lait");
    expect(
      serverText(tx, "Commande ORD-1 (pending) en attente depuis 24 min — Serveur : Amine.")
    ).toBe("Order ORD-1 has been waiting for 24 min — waiter: Amine.");
    expect(serverText(tx, "Phrase inconnue")).toBe("Phrase inconnue");
    expect(cafeStatusText(tx, "Ouvert · Ferme à 23:00", true)).toBe("Open · Closes at 23:00");
    expect(cafeStatusText(tx, "Fermé aujourd'hui", false)).toBe("Closed today");
  });
});
