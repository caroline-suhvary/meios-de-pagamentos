"use server";

import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

export type CheckoutState = { error: string | null };

/** Pede à API um pagamento e manda a pessoa para a página do provedor. */
export async function startCheckout(_prev: CheckoutState, formData: FormData): Promise<CheckoutState> {
  const slug = String(formData.get("slug") ?? "");
  const loginUrl = `/entrar?next=/produtos/${encodeURIComponent(slug)}`;

  const token = await getSessionToken();
  if (!token) redirect(loginUrl);

  let res: Response;
  try {
    res = await fetch(`${API_URL}/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ productSlug: slug, provider: "STRIPE" }),
    });
  } catch {
    return { error: "A API não respondeu. Confira se ela está rodando." };
  }

  if (res.status === 401) redirect(loginUrl);
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { message?: string } | null;
    return { error: body?.message ?? "Não consegui iniciar o pagamento. Tente de novo." };
  }

  const { redirectUrl } = (await res.json()) as { redirectUrl: string };
  redirect(redirectUrl);
}
