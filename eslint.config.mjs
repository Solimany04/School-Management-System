import { createRequire } from "node:module";
import { defineConfig, globalIgnores } from "eslint/config";

// typescript-eslint (used by eslint-config-next 16) does not support the
// TypeScript 7 JS API yet (https://github.com/typescript-eslint/typescript-eslint/issues/10940).
// Point ONLY ESLint's `require("typescript")` at the TS 6 API shim
// (devDependency `typescript6`); TS 7 still owns `tsc` / `npm run typecheck`.
// Remove this block once typescript-eslint supports TS >= 7.1.
const require = createRequire(import.meta.url);
const Module = require("node:module");
const originalLoad = Module._load;
Module._load = function (request, ...rest) {
  return originalLoad.call(this, request === "typescript" ? "typescript6" : request, ...rest);
};

const { default: nextVitals } = await import("eslint-config-next/core-web-vitals");
const { default: nextTs } = await import("eslint-config-next/typescript");

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Tutorial-era form/table props are loosely typed (`data?: any`). Tracked
      // as tech debt for v0.4 (typed API models); warn instead of failing CI.
      "@typescript-eslint/no-explicit-any": "warn",
    },
  },
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts"]),
]);
