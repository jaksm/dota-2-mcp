"use client";

import { useState } from "react";

type InstallCopyButtonProps = {
  text: string;
};

export function InstallCopyButton({ text }: InstallCopyButtonProps) {
  const [copied, setCopied] = useState(false);

  async function copyText() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1400);
  }

  return (
    <button type="button" className="copy-button" onClick={copyText}>
      {copied ? "Copied" : "Copy"}
    </button>
  );
}
