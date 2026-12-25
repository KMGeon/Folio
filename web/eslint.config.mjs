import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // The signed-in screens are built from shadcn parts (src/components/ui), the public pixel pages from Astryx.
  // Two kits on one screen is how corners, sizes and drop-downs drifted apart before.
  {
    files: [
      "src/app/(app)/**/*.{ts,tsx}",
      "src/components/{app,home,inbox,jobs,memory,settings,start,tokens,api-docs,ui}/**/*.{ts,tsx}",
    ],
    // The highlighted code block is shared with the public docs; shadcn has none.
    ignores: ["**/*.test.tsx", "src/components/app/code-block.tsx"],
    rules: {
      "no-restricted-imports": [
        "error",
        { patterns: [{ group: ["@astryxdesign/*"], message: "로그인한 화면은 components/ui(shadcn)와 components/app을 쓴다 (docs/design-system.md)." }] },
      ],
      "no-restricted-syntax": [
        "error",
        { selector: "JSXOpeningElement[name.name='select']", message: "components/app/select-field.tsx를 쓴다." },
      ],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "playwright-report/**",
    "test-results/**",
  ]),
]);

export default eslintConfig;
