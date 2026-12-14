"use client";

import { useActionState } from "react";
import { SubmitButton } from "@/components/SubmitButton";
import { startCheckout, type CheckoutState } from "./actions";

const initial: CheckoutState = { error: null };

export function CheckoutForm({ slug }: { slug: string }) {
  const [state, action] = useActionState(startCheckout, initial);
  return (
    <form action={action}>
      <input type="hidden" name="slug" value={slug} />
      {state.error && (
        <p className="form-error form-error--box" role="alert">
          {state.error}
        </p>
      )}
      <SubmitButton pendingLabel="Abrindo o pagamento…">Comprar com cartão</SubmitButton>
    </form>
  );
}
