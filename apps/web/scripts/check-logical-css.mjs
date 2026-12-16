/**
 * Fails if any CSS under src/ uses physical (left/right) layout properties.
 * Use the logical ones instead: margin-inline-start, padding-inline-end,
 * inset-inline-start, border-inline-start, text-align: start, float: inline-start.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../src/", import.meta.url));

export const PHYSICAL_CSS = [
  /(?<![\w-])(margin|padding|border|scroll-margin|scroll-padding)-(left|right)\b/,
  /(?<![\w-])(left|right)\s*:/,
  /(?<![\w-])border-(top|bottom)-(left|right)-radius\b/,
  /(?<![\w-])text-align\s*:\s*(left|right)\b/,
  /(?<![\w-])(float|clear)\s*:\s*(left|right)\b/,
];

function* cssFiles(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* cssFiles(path);
    else if (name.endsWith(".css")) yield path;
  }
}

export function findPhysicalCss(source) {
  const problems = [];
  source.split("\n").forEach((line, i) => {
    const code = line.replace(/\/\*.*?\*\//g, "");
    if (PHYSICAL_CSS.some((re) => re.test(code))) problems.push({ line: i + 1, text: line.trim() });
  });
  return problems;
}

const runDirectly = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (runDirectly) {
  let failed = false;
  for (const file of cssFiles(ROOT)) {
    for (const p of findPhysicalCss(readFileSync(file, "utf8"))) {
      failed = true;
      console.error(`${relative(process.cwd(), file)}:${p.line}  physical CSS property: ${p.text}`);
    }
  }
  if (failed) {
    console.error("\nUse logical properties (…-inline-start/end, text-align: start) so RTL works.");
    process.exit(1);
  }
  console.log("CSS logical-property check passed.");
}
