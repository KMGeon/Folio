"use client";

import { CodeBlock as AstryxCodeBlock } from "@astryxdesign/core/CodeBlock";

/** Fixed-width code with a copy button, for setup steps and token snippets. */
export function CodeBlock({
  code,
  language = "plaintext",
  hasCopyButton = true,
  title,
}: {
  code: string;
  language?: string;
  /** Turn off when the caller puts its own copy button next to the block. */
  hasCopyButton?: boolean;
  /** Where the code goes ("터미널", "Python"): shown in a header in place of the language's name. */
  title?: string;
}) {
  return (
    <AstryxCodeBlock
      code={code}
      language={language}
      title={title}
      hasLanguageLabel={title ? false : undefined}
      width="100%"
      isWrapped
      hasCopyButton={hasCopyButton}
    />
  );
}
