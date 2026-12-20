"use client";

import { CodeBlock as AstryxCodeBlock } from "@astryxdesign/core/CodeBlock";

/** Fixed-width code with a copy button, for setup steps and token snippets. */
export function CodeBlock({
  code,
  language = "plaintext",
  hasCopyButton = true,
}: {
  code: string;
  language?: string;
  /** Turn off when the caller puts its own copy button next to the block. */
  hasCopyButton?: boolean;
}) {
  return (
    <AstryxCodeBlock
      code={code}
      language={language}
      width="100%"
      isWrapped
      hasCopyButton={hasCopyButton}
    />
  );
}
