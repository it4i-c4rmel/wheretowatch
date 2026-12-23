import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

import logical from "./eslint-rules/logical-classes.mjs";

const config = [
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { logical },
    rules: { "logical/no-physical-classes": "error" },
  },
  {
    ignores: [
      ".next/**",
      "node_modules/**",
      ".playwright/**",
      "next-env.d.ts",
      "src/lib/api/schema.ts",
    ],
  },
];

export default config;
