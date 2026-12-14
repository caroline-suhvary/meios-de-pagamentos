import { cache } from "react";
import { cookies } from "next/headers";
import { API_URL } from "@/lib/api";

export const SESSION_COOKIE = "cc_session";

export type User = { id: string; email: string };

/** Só aceita caminhos internos ("/produtos/x"), nunca outro site. */
export function safeNext(value: unknown): string {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return "/";
  }
  return value;
}

export async function getSessionToken(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}

/** Quem está logado, ou null. Roda só no servidor; o navegador nunca vê o token. */
export const getCurrentUser = cache(async (): Promise<User | null> => {
  const token = await getSessionToken();
  if (!token) return null;
  try {
    const res = await fetch(`${API_URL}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as User;
  } catch {
    return null;
  }
});
