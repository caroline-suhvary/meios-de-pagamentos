import { Injectable, Logger, ServiceUnavailableException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";

@Injectable()
export class MailService {
  private readonly logger = new Logger("Mail");
  private readonly apiKey: string;
  private readonly from: string;
  /** DEMO_LOGIN=true: site de demonstração, o link volta para a tela em vez de ir por e-mail. */
  private readonly demo: boolean;

  constructor(config: ConfigService) {
    this.apiKey = (config.get<string>("RESEND_API_KEY") ?? "").trim();
    this.from = (config.get<string>("EMAIL_FROM") ?? "").trim() || "Checkout Cursos <onboarding@resend.dev>";
    this.demo = (config.get<string>("DEMO_LOGIN") ?? "").trim().toLowerCase() === "true";
    if (this.demo) this.logger.warn("DEMO_LOGIN=true: o link de acesso aparece na tela, sem e-mail.");
  }

  /** "email" quando o Resend está configurado; "console" quando o link só aparece no terminal. */
  get mode(): "email" | "console" | "demo" {
    if (this.demo) return "demo";
    return this.apiKey ? "email" : "console";
  }

  async sendMagicLink(to: string, url: string, minutes: number) {
    if (this.demo) return; // o link vai na resposta da API
    if (!this.apiKey) {
      this.logger.log(`\n\n  Link de acesso para ${to} (vale ${minutes} minutos):\n  ${url}\n`);
      return;
    }

    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${this.apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        from: this.from,
        to: [to],
        subject: "Seu link de acesso ao Checkout Cursos",
        text: `Use este link para entrar (vale ${minutes} minutos e funciona uma vez):\n\n${url}\n\nSe não foi você que pediu, ignore este e-mail.`,
        html: `
          <div style="font-family:system-ui,sans-serif;max-width:480px;margin:auto;padding:24px;color:#1c1b19">
            <h1 style="font-size:20px;margin:0 0 12px">Entrar no Checkout Cursos</h1>
            <p style="margin:0 0 20px">Clique no botão para entrar. O link vale ${minutes} minutos e funciona uma vez.</p>
            <a href="${url}" style="display:inline-block;background:#3b3bd6;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Entrar</a>
            <p style="margin:24px 0 0;color:#6b6860;font-size:13px">Se não foi você que pediu, ignore este e-mail.</p>
          </div>`,
      }),
    });

    if (!res.ok) {
      this.logger.error(`Resend respondeu ${res.status}: ${await res.text()}`);
      throw new ServiceUnavailableException("Não consegui enviar o e-mail agora. Tente de novo em instantes.");
    }
  }
}
