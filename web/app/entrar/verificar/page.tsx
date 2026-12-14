import type { Metadata } from "next";
import Link from "next/link";
import { verifyMagicLink } from "../actions";
import { SubmitButton } from "@/components/SubmitButton";

export const metadata: Metadata = { title: "Entrar · Checkout Cursos" };

// O link do e-mail só abre esta página. Quem entra é o clique no botão:
// alguns programas de e-mail abrem links sozinhos para checar segurança,
// e isso gastaria o link se ele entrasse direto.
export default async function VerifyPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;

  if (!token) {
    return (
      <section className="auth">
        <div className="auth-card">
          <h1>Link incompleto</h1>
          <p className="auth-lead">Abra o link direto do e-mail ou peça um novo.</p>
          <Link href="/entrar" className="button">
            Pedir novo link
          </Link>
        </div>
      </section>
    );
  }

  return (
    <section className="auth">
      <div className="auth-card">
        <h1>Quase lá</h1>
        <p className="auth-lead">Clique no botão para entrar na sua conta.</p>
        <form action={verifyMagicLink}>
          <input type="hidden" name="token" value={token} />
          <SubmitButton pendingLabel="Entrando...">Entrar</SubmitButton>
        </form>
      </div>
    </section>
  );
}
