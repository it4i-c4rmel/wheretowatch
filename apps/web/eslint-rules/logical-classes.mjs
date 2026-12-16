/**
 * ESLint plugin: forbid physical (left/right) Tailwind classes so layouts mirror in RTL.
 * `ml-4` -> `ms-4`, `text-left` -> `text-start`, `rounded-tl-lg` -> `rounded-ss-lg`, ...
 * Checks string literals and template strings inside `className` and in calls to
 * class helpers (cn, clsx, cva, twMerge).
 */

// Physical prefix -> logical prefix. Longest prefixes are matched first.
export const LOGICAL = {
  "scroll-ml": "scroll-ms",
  "scroll-mr": "scroll-me",
  "scroll-pl": "scroll-ps",
  "scroll-pr": "scroll-pe",
  "rounded-tl": "rounded-ss",
  "rounded-tr": "rounded-se",
  "rounded-bl": "rounded-es",
  "rounded-br": "rounded-ee",
  "rounded-l": "rounded-s",
  "rounded-r": "rounded-e",
  "border-l": "border-s",
  "border-r": "border-e",
  "text-left": "text-start",
  "text-right": "text-end",
  "float-left": "float-start",
  "float-right": "float-end",
  "clear-left": "clear-start",
  "clear-right": "clear-end",
  left: "start",
  right: "end",
  ml: "ms",
  mr: "me",
  pl: "ps",
  pr: "pe",
};

const PREFIXES = Object.keys(LOGICAL).sort((a, b) => b.length - a.length);
const CLASS_HELPERS = new Set(["cn", "clsx", "cva", "twMerge"]);

/** Returns { cls, suggestion } for the first physical class in `text`, or null. */
export function findPhysicalClass(text) {
  for (const raw of text.split(/\s+/)) {
    if (!raw) continue;
    // Drop variants (`md:`, `hover:`, `rtl:`...) and the important/negative markers.
    const utility = raw.slice(raw.lastIndexOf(":") + 1).replace(/^!/, "");
    const negative = utility.startsWith("-");
    const bare = negative ? utility.slice(1) : utility;
    for (const prefix of PREFIXES) {
      if (bare === prefix || bare.startsWith(`${prefix}-`)) {
        const fixed = LOGICAL[prefix] + bare.slice(prefix.length);
        return { cls: raw, suggestion: raw.replace(bare, fixed) };
      }
    }
  }
  return null;
}

/** @type {import("eslint").Rule.RuleModule} */
const rule = {
  meta: {
    type: "problem",
    docs: { description: "Use logical (start/end) Tailwind classes so RTL layouts mirror" },
    messages: {
      physical: "'{{cls}}' is a physical (left/right) class. Use '{{suggestion}}' so RTL works.",
    },
    schema: [],
  },
  create(context) {
    function check(node, text) {
      const hit = typeof text === "string" ? findPhysicalClass(text) : null;
      if (hit) context.report({ node, messageId: "physical", data: hit });
    }
    function inClassContext(node) {
      for (let p = node.parent; p; p = p.parent) {
        if (p.type === "JSXAttribute") return p.name?.name === "className";
        if (p.type === "CallExpression" && CLASS_HELPERS.has(p.callee?.name)) return true;
      }
      return false;
    }
    return {
      Literal(node) {
        if (typeof node.value === "string" && inClassContext(node)) check(node, node.value);
      },
      TemplateElement(node) {
        if (inClassContext(node)) check(node, node.value.cooked ?? node.value.raw);
      },
    };
  },
};

export { rule as noPhysicalClasses };

/** @type {import("eslint").ESLint.Plugin} */
const plugin = { rules: { "no-physical-classes": rule } };

export default plugin;
