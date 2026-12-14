import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getCurrentUser, safeNext } from "@/lib/auth";
import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Entrar · Checkout Cursos" };

const ERRORS: Record<string, string> = {
  link: "Esse link expirou ou já foi usado. Peça um novo abaixo.",
  api: "A API não respondeu. Confira se ela está rodando e tente de novo.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; erro?: string }>;
}) {
  const { next: rawNext, erro } = await searchParams;
  const next = safeNext(rawNext);

  if (await getCurrentUser()) redirect(next);

  const buying = next.startsWith("/produtos/");

  return (
    <section className="auth">
      <div className="auth-card">
        <h1>Entrar</h1>
        <p className="auth-lead">
          {buying ? "Para continuar a compra, entre com seu e-mail." : "Entre com seu e-mail para ver suas compras."}{" "}
          Sem senha: mandamos um link de acesso.
        </p>
        {erro && ERRORS[erro] ? (
          <p className="form-error form-error--box" role="alert">
            {ERRORS[erro]}
          </p>
        ) : null}
        <LoginForm next={next} />
      </div>
    </section>
  );
}
