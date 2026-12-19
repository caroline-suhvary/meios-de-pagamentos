"""
Checkout Cursos - etapa 6: login em modo demonstração (sem Resend)

Rode na pasta raiz do projeto (a que tem api/ e web/):
    python setup_etapa6.py

Com DEMO_LOGIN=true na API, quem digita um e-mail recebe o link de acesso
na própria tela, sem e-mail. Sem a variável, tudo continua como antes.
Não mexe em .env, .env.local nem package.json. Pode rodar duas vezes.
"""
from pathlib import Path
import shutil
import sys

ROOT = Path.cwd()
MARK = "DEMO_LOGIN"


def fail(msg):
    print(f"\nERRO: {msg}")
    sys.exit(1)


if not (ROOT / "api").is_dir() or not (ROOT / "web").is_dir():
    fail("rode este script na pasta raiz do projeto (a que tem as pastas api e web).")


def patch(rel, edits, marker):
    path = ROOT / rel
    if not path.exists():
        fail(f"não achei {rel}")
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"  já aplicado: {rel}")
        return
    new = text.replace("\r\n", "\n")
    for old, rep in edits:
        if old not in new:
            fail(f"{rel} está diferente do esperado. Nada foi alterado nele.\nTrecho não encontrado:\n{old}")
        new = new.replace(old, rep, 1)
    shutil.copyfile(path, path.with_name(path.name + ".bak-etapa6"))
    path.write_text(new, encoding="utf-8", newline="\n")
    print(f"  alterado: {rel}")


print("Etapa 6: login em modo demonstração")

# ---------- API: mail.service.ts ----------
patch("api/src/auth/mail.service.ts", [
    ("""  private readonly from: string;
""", """  private readonly from: string;
  /** DEMO_LOGIN=true: site de demonstração, o link volta para a tela em vez de ir por e-mail. */
  private readonly demo: boolean;
"""),
    ("""    this.from = (config.get<string>("EMAIL_FROM") ?? "").trim() || "Checkout Cursos <onboarding@resend.dev>";
""", """    this.from = (config.get<string>("EMAIL_FROM") ?? "").trim() || "Checkout Cursos <onboarding@resend.dev>";
    this.demo = (config.get<string>("DEMO_LOGIN") ?? "").trim().toLowerCase() === "true";
    if (this.demo) this.logger.warn("DEMO_LOGIN=true: o link de acesso aparece na tela, sem e-mail.");
"""),
    ("""  get mode(): "email" | "console" {
    return this.apiKey ? "email" : "console";
  }
""", """  get mode(): "email" | "console" | "demo" {
    if (this.demo) return "demo";
    return this.apiKey ? "email" : "console";
  }
"""),
    ("""  async sendMagicLink(to: string, url: string, minutes: number) {
    if (!this.apiKey) {""", """  async sendMagicLink(to: string, url: string, minutes: number) {
    if (this.demo) return; // o link vai na resposta da API
    if (!this.apiKey) {"""),
], MARK)

# ---------- API: auth.service.ts ----------
patch("api/src/auth/auth.service.ts", [
    ("""    if (recent) return { delivery: this.mail.mode };
""", """    // No modo demonstração (DEMO_LOGIN) não há e-mail para economizar: sempre gera um link novo.
    if (recent && this.mail.mode !== "demo") return { delivery: this.mail.mode };
"""),
    ("""      throw err;
    }
    return { delivery: this.mail.mode };
""", """      throw err;
    }
    if (this.mail.mode === "demo") {
      return { delivery: this.mail.mode, demoPath: `${url.pathname}${url.search}` };
    }
    return { delivery: this.mail.mode };
"""),
], "DEMO_LOGIN")

# ---------- Web: actions.ts ----------
patch("web/app/entrar/actions.ts", [
    ("""  | { status: "sent"; email: string; next: string; delivery: "email" | "console" }
""", """  | { status: "sent"; email: string; next: string; delivery: "email" | "console" | "demo"; demoPath?: string }
"""),
    ("""  const data = (await res.json()) as { delivery: "email" | "console" };
  return { status: "sent", email, next, delivery: data.delivery };
""", """  // DEMO_LOGIN na API: o link vem na resposta e aparece na tela.
  const data = (await res.json()) as { delivery: "email" | "console" | "demo"; demoPath?: string };
  const demoPath =
    data.delivery === "demo" && typeof data.demoPath === "string" && data.demoPath.startsWith("/entrar/verificar?token=")
      ? data.demoPath
      : undefined;
  return { status: "sent", email, next, delivery: data.delivery, demoPath };
"""),
], "DEMO_LOGIN")

# ---------- Web: LoginForm.tsx ----------
patch("web/app/entrar/LoginForm.tsx", [
    ("""  if (state.status === "sent") {
    return (""", """  // DEMO_LOGIN na API: site de demonstração, o link aparece aqui em vez de ir por e-mail.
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
    return ("""),
], "DEMO_LOGIN")

# ---------- Web: CSS ----------
css = ROOT / "web/app/globals.css"
if not css.exists():
    fail("não achei web/app/globals.css")
css_text = css.read_text(encoding="utf-8")
if ".demo-badge" in css_text:
    print("  já aplicado: web/app/globals.css")
else:
    shutil.copyfile(css, css.with_name(css.name + ".bak-etapa6"))
    css.write_text(css_text.rstrip() + """

/* Etapa 6: login em modo demonstração (DEMO_LOGIN) */
.demo-badge {
  display: inline-block;
  margin: 0 0 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--ticket);
  color: var(--ticket-ink);
  font-size: 0.8rem;
  font-weight: 700;
}

.auth-sent .demo-hint {
  margin-top: 16px;
}
""", encoding="utf-8", newline="\n")
    print("  alterado: web/app/globals.css")

# ---------- .gitignore ----------
gi = ROOT / ".gitignore"
if gi.exists():
    g = gi.read_text(encoding="utf-8")
    if "*.bak-etapa6" not in g:
        gi.write_text(g.rstrip() + "\n*.bak-etapa6\n", encoding="utf-8", newline="\n")
        print("  alterado: .gitignore")

# ---------- api/.env.example ----------
ex = ROOT / "api/.env.example"
if ex.exists():
    e = ex.read_text(encoding="utf-8")
    if "DEMO_LOGIN" not in e:
        ex.write_text(e.rstrip() + "\n\n# true = link de login aparece na tela (site de demonstração, sem e-mail)\nDEMO_LOGIN=false\n",
                      encoding="utf-8", newline="\n")
        print("  alterado: api/.env.example")

print("""
Pronto. Próximos passos:
  1. Em api/.env (local), acrescente:  DEMO_LOGIN=true
  2. Reinicie a API (npm run start:dev dentro de api) e o site (npm run dev dentro de web)
  3. Teste em /entrar: o link deve aparecer na tela
  4. git add .  /  git commit -m "login em modo demonstração"  /  git push
  5. Na Vercel, projeto da API: variável DEMO_LOGIN = true e Redeploy
""")
