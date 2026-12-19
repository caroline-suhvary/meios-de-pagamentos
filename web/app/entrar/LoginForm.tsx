"use client";

import { useActionState } from "react";
import { requestMagicLink, type LoginState } from "./actions";

const initial: LoginState = { status: "idle" };

export function LoginForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState(requestMagicLink, initial);

  // DEMO_LOGIN na API: site de demonstração, o link aparece aqui em vez de ir por e-mail.
  if (state.status === "sent" && state.delivery === "demo" && state.demoPath) {
    return (
      <div className="auth-sent" role="status">
        <p className="demo-badge">Modo demonstração</p>
        <h2>Seu link de acesso</h2>
        <p>
          Em um site real, este link iria para o e-mail <strong>{state.email}</strong>. Aqui ele aparece na tela
          para você testar sem precisar de e-mail. Vale por 15 minutos e funciona uma vez.
        </p>
        <a className="button" href={state.demoPath}>
          Abrir link de acesso
        </a>
        <p className="hint demo-hint">
          É um site de testes: os pagamentos usam o modo de teste do Stripe e nenhum dinheiro de verdade é cobrado.
        </p>
      </div>
    );
  }

  if (state.status === "sent") {
    return (
      <div className="auth-sent" role="status">
        <h2>Confira seu e-mail</h2>
        <p>
          Mandamos um link de acesso para <strong>{state.email}</strong>. Ele vale por 15 minutos e
          funciona uma vez.
        </p>
        {state.delivery === "console" ? (
          <p className="hint">
            Modo de desenvolvimento: sem o Resend configurado, o link aparece no terminal da API.
          </p>
        ) : null}
        <form action={action} className="auth-resend">
          <input type="hidden" name="email" value={state.email} />
          <input type="hidden" name="next" value={state.next} />
          <span>Não chegou?</span>
          <button className="link-button" type="submit" disabled={pending}>
            {pending ? "Enviando..." : "Enviar de novo"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <form action={action} className="auth-form">
      <input type="hidden" name="next" value={next} />
      <label htmlFor="email">E-mail</label>
      <input
        id="email"
        name="email"
        type="email"
        required
        autoComplete="email"
        placeholder="voce@exemplo.com"
        defaultValue={state.status === "error" ? state.email : ""}
        aria-invalid={state.status === "error"}
        aria-describedby={state.status === "error" ? "email-erro" : undefined}
      />
      {state.status === "error" ? (
        <p id="email-erro" className="form-error" role="alert">
          {state.message}
        </p>
      ) : null}
      <button className="button" type="submit" disabled={pending}>
        {pending ? "Enviando..." : "Receber link de acesso"}
      </button>
    </form>
  );
}
