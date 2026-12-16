import { RuleTester } from "eslint";
import { describe, expect, it } from "vitest";

import { findPhysicalClass, noPhysicalClasses } from "../eslint-rules/logical-classes.mjs";
import { findPhysicalCss } from "../scripts/check-logical-css.mjs";

describe("findPhysicalClass", () => {
  it.each([
    ["ml-4", "ms-4"],
    ["pr-2", "pe-2"],
    ["md:pl-6", "md:ps-6"],
    ["-mr-1", "-me-1"],
    ["left-0", "start-0"],
    ["hover:right-2", "hover:end-2"],
    ["text-left", "text-start"],
    ["rounded-tl-lg", "rounded-ss-lg"],
    ["rounded-r", "rounded-e"],
    ["border-l-2", "border-s-2"],
    ["scroll-ml-4", "scroll-ms-4"],
    ["!pl-1", "!ps-1"],
  ])("flags %s and suggests %s", (cls, suggestion) => {
    expect(findPhysicalClass(`flex ${cls} gap-2`)).toEqual({ cls, suggestion });
  });

  it.each([
    "ms-4 pe-2 start-0 text-start rounded-ss-lg border-s",
    "mx-auto px-5 py-2 inset-0 inset-x-0",
    "prose place-items-center pl" + "ace-self-end", // words that merely start with pl/pr
    "rtl:-scale-x-100 text-lg leading-tight",
  ])("accepts %s", (classes) => {
    expect(findPhysicalClass(classes)).toBeNull();
  });
});

// ESLint's RuleTester picks up Vitest's global describe/it (vitest.config: globals).
new RuleTester({
  languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
}).run("no-physical-classes", noPhysicalClasses, {
  valid: [
    '<div className="ms-4 text-start" />',
    "<div className={`ps-2 ${x}`} />",
    'cn("pe-4", cond && "end-0")',
    'const label = "left-handed";', // not a class string
    '<div title="pl-4" />',
  ],
  invalid: [
    { code: '<div className="flex ml-4" />', errors: [{ messageId: "physical" }] },
    { code: "<div className={`p-2 ${a} text-right`} />", errors: [{ messageId: "physical" }] },
    { code: '<div className={active ? "pl-2" : "ps-2"} />', errors: [{ messageId: "physical" }] },
    { code: 'clsx("rounded-bl-md")', errors: [{ messageId: "physical" }] },
  ],
});

describe("findPhysicalCss", () => {
  it("flags physical properties", () => {
    const css = [
      ".a { margin-left: 1rem; }",
      ".b { padding-right: 2px }",
      ".c { left: 0; }",
      ".d { text-align: right; }",
      ".e { border-top-left-radius: 4px; }",
      ".f { float: left; }",
    ].join("\n");
    expect(findPhysicalCss(css).map((p) => p.line)).toEqual([1, 2, 3, 4, 5, 6]);
  });

  it("accepts logical properties and lookalikes", () => {
    const css = [
      ".a { margin-inline-start: 1rem; inset: 0; }",
      ".b { text-align: start; float: inline-end; }",
      ".c { background: radial-gradient(at 15% 10%, red, blue); }",
      "/* margin-left: in a comment is fine */",
      ".d { --sidebar-left: 1px; }",
    ].join("\n");
    expect(findPhysicalCss(css)).toEqual([]);
  });
});
