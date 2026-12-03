/**
 * Fails if analyst code, or code shared with the analyst view, imports the
 * Tier 1 loader or the RawReport type. Types block Tier 1 data from analyst
 * props; this blocks the import path itself.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const GUARDED = ["app/analyst", "components/analyst", "components/shared"];
const FORBIDDEN = [/server\/tier1/, /server\/zuziReports/, /\bRawReport\b/, /tier1-raw-reports/];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? files(p) : /\.(ts|tsx)$/.test(p) ? [p] : [];
  });
}

const problems: string[] = [];
for (const dir of GUARDED) {
  for (const file of files(dir)) {
    readFileSync(file, "utf8")
      .split("\n")
      .forEach((line, i) => {
        if (line.trimStart().startsWith("//") || line.trimStart().startsWith("*")) return;
        for (const pattern of FORBIDDEN) if (pattern.test(line)) problems.push(`${file}:${i + 1}  ${line.trim()}`);
      });
  }
}

if (problems.length > 0) {
  console.error("Tier 1 boundary broken. Analyst and shared code must not touch Tier 1:\n" + problems.join("\n"));
  process.exit(1);
}
console.log(`Tier 1 boundary OK (${GUARDED.join(", ")})`);
