"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

/**
 * Recarrega o pedido a cada 3s por um tempo, e oferece o botão "Já paguei".
 * Cartão: ~1 minuto (20 vezes). Pix: a pessoa ainda vai abrir o banco, então
 * a página do Pix pede mais vezes.
 */
export function CheckAgain({ autoTries = 20 }: { autoTries?: number }) {
  const router = useRouter();
  const [checking, startCheck] = useTransition();
  const [tries, setTries] = useState(0);

  useEffect(() => {
    if (tries >= autoTries) return;
    const timer = setTimeout(() => {
      startCheck(() => router.refresh());
      setTries((n) => n + 1);
    }, 3000);
    return () => clearTimeout(timer);
  }, [tries, autoTries, router]);

  return (
    <button
      type="button"
      className="button"
      disabled={checking}
      onClick={() => startCheck(() => router.refresh())}
    >
      {checking ? "Verificando…" : "Já paguei, verificar agora"}
    </button>
  );
}
