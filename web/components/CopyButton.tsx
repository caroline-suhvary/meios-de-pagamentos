"use client";

import { useState } from "react";

export function CopyButton({ text, label = "Copiar código" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Sem permissão para a área de transferência: dá pra copiar do campo de texto.
    }
  }

  return (
    <button type="button" className="button button--secondary" onClick={copy}>
      {copied ? "Copiado!" : label}
    </button>
  );
}
