"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";
import { SESSION_COOKIE, safeNext } from "@/lib/auth";

export type LoginState =
  | { status: "idle" }
  | { status: "sent"; email: string; next: string; delivery: "email" | "console" | "demo"; demoPath?: string }
  | { status: "error"; message: string; email: string };

export async function requestMagicLink(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = String(formData.get("email") ?? "").trim();
  const next = safeNext(formData.get("next"));
  if (!email) return { status: "error", message: "Informe seu e-mail.", email };

  let res: Response;
  try {
    res = await fetch(`${API_URL}/auth/magic-link`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, redirectTo: next }),
    });
  } catch {
    return { status: "error", message: "A API não respondeu. Confira se ela está rodando.", email };
  }

  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { message?: string } | null;
    return { status: "error", message: body?.message ?? "Não consegui enviar o link. Tente de novo.", email };
  }

  // DEMO_LOGIN na API: o link vem na resposta e aparece na tela.
  const data = (await res.json()) as { delivery: "email" | "console" | "demo"; demoPath?: string };
  const demoPath =
    data.delivery === "demo" && typeof data.demoPath === "string" && data.demoPath.startsWith("/entrar/verificar?token=")
      ? data.demoPath
      : undefined;
  return { status: "sent", email, next, delivery: data.delivery, demoPath };
}

export async function verifyMagicLink(formData: FormData) {
  const token = String(formData.get("token") ?? "");

  let res: Response | null = null;
  try {
    res = await fetch(`${API_URL}/auth/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
  } catch {
    res = null;
  }
  if (!res) redirect("/entrar?erro=api");
  if (!res.ok) redirect("/entrar?erro=link");

  const data = (await res.json()) as { sessionToken: string; expiresAt: string; redirectTo: string };
  (await cookies()).set(SESSION_COOKIE, data.sessionToken, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    expires: new Date(data.expiresAt),
  });
  redirect(safeNext(data.redirectTo));
}

export async function logout() {
  const store = await cookies();
  const token = store.get(SESSION_COOKIE)?.value;
  if (token) {
    try {
      await fetch(`${API_URL}/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } });
    } catch {
      // Mesmo sem API, a sessão sai do navegador.
    }
  }
  store.delete(SESSION_COOKIE);
  redirect("/");
}
