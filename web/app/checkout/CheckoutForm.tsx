"use client";

import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { startCheckout, type CheckoutState } from "./actions";

const initial: CheckoutState = { error: null };

type Method = "CARD" | "PIX";

/** Botão que sabe se foi ele o clicado (o formulário tem dois). */
function PayButton({ method, label, secondary }: { method: Method; label: string; secondary?: boolean }) {
  const { pending, data } = useFormStatus();
  const mine = pending && data?.get("method") === method;
  return (
    <button
      type="submit"
      name="method"
      value={method}
      disabled={pending}
      className={secondary ? "button button--secondary" : "button"}
    >
      {mine ? (method === "PIX" ? "Gerando o Pix…" : "Abrindo o pagamento…") : label}
    </button>
  );
}

export function CheckoutForm({ slug }: { slug: string }) {
  const [state, action] = useActionState(startCheckout, initial);
  return (
    <form action={action} className="pay-form">
      <input type="hidden" name="slug" value={slug} />
      {state.error && (
        <p className="form-error form-error--box" role="alert">
          {state.error}
        </p>
      )}
      <PayButton method="PIX" label="Pagar com Pix" />
      <PayButton method="CARD" label="Pagar com cartão" secondary />
    </form>
  );
}
