"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

const AUTO_TRIES = 20; // ~1 minuto conferindo sozinho

/** Recarrega o pedido a cada 3s por um tempo, e oferece o botão "Já paguei". */
export function CheckAgain() {
  const router = useRouter();
  const [checking, startCheck] = useTransition();
  const [tries, setTries] = useState(0);

  useEffect(() => {
    if (tries >= AUTO_TRIES) return;
    const timer = setTimeout(() => {
      startCheck(() => router.refresh());
      setTries((n) => n + 1);
    }, 3000);
    return () => clearTimeout(timer);
  }, [tries, router]);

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
