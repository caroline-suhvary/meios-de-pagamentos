import { BadRequestException, Injectable, UnauthorizedException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import { PrismaService } from "../prisma/prisma.service.js";
import { MailService } from "./mail.service.js";
import { hashToken, newToken } from "./token.js";

const LINK_MINUTES = 15;
const SESSION_DAYS = 30;
const RESEND_COOLDOWN_SECONDS = 60;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const INVALID_LINK = "Esse link expirou ou já foi usado. Peça um novo.";

export type AuthUser = { id: string; email: string };

/** Só aceita caminhos internos ("/produtos/x"), nunca outro site. */
export function safeRedirect(value: unknown): string {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return "/";
  }
  return value.slice(0, 300);
}

@Injectable()
export class AuthService {
  private readonly webUrl: string;

  constructor(
    private readonly prisma: PrismaService,
    private readonly mail: MailService,
    config: ConfigService,
  ) {
    this.webUrl = config.get<string>("WEB_URL") ?? "http://localhost:3000";
  }

  async requestLink(rawEmail: unknown, redirectTo: unknown) {
    if (typeof rawEmail !== "string" || !rawEmail.trim()) throw new BadRequestException("Informe seu e-mail.");
    const email = rawEmail.trim().toLowerCase();
    if (email.length > 254 || !EMAIL_RE.test(email)) throw new BadRequestException("Esse e-mail não parece válido.");

    // Evita mandar vários e-mails seguidos para o mesmo endereço.
    const recent = await this.prisma.loginToken.findFirst({
      where: { email, usedAt: null, createdAt: { gt: new Date(Date.now() - RESEND_COOLDOWN_SECONDS * 1000) } },
    });
    // No modo demonstração (DEMO_LOGIN) não há e-mail para economizar: sempre gera um link novo.
    if (recent && this.mail.mode !== "demo") return { delivery: this.mail.mode };

    const { token, hash } = newToken();
    const row = await this.prisma.loginToken.create({
      data: {
        email,
        tokenHash: hash,
        redirectTo: safeRedirect(redirectTo),
        expiresAt: new Date(Date.now() + LINK_MINUTES * 60 * 1000),
      },
    });

    const url = new URL("/entrar/verificar", this.webUrl);
    url.searchParams.set("token", token);
    try {
      await this.mail.sendMagicLink(email, url.toString(), LINK_MINUTES);
    } catch (err) {
      await this.prisma.loginToken.delete({ where: { id: row.id } });
      throw err;
    }
    if (this.mail.mode === "demo") {
      return { delivery: this.mail.mode, demoPath: `${url.pathname}${url.search}` };
    }
    return { delivery: this.mail.mode };
  }

  async verify(rawToken: unknown) {
    if (typeof rawToken !== "string" || rawToken.length < 20 || rawToken.length > 200) {
      throw new UnauthorizedException(INVALID_LINK);
    }
    const hash = hashToken(rawToken);
    const now = new Date();

    return this.prisma.$transaction(async (tx) => {
      // Marca como usado só se ainda não foi usado e não expirou: um link nunca entra duas vezes.
      const used = await tx.loginToken.updateMany({
        where: { tokenHash: hash, usedAt: null, expiresAt: { gt: now } },
        data: { usedAt: now },
      });
      if (used.count !== 1) throw new UnauthorizedException(INVALID_LINK);

      const login = await tx.loginToken.findUniqueOrThrow({ where: { tokenHash: hash } });
      // Os outros links pendentes desse e-mail deixam de valer.
      await tx.loginToken.updateMany({ where: { email: login.email, usedAt: null }, data: { usedAt: now } });

      const user = await tx.user.upsert({
        where: { email: login.email },
        create: { email: login.email },
        update: {},
      });

      const session = newToken();
      const expiresAt = new Date(now.getTime() + SESSION_DAYS * 24 * 60 * 60 * 1000);
      await tx.session.create({ data: { tokenHash: session.hash, userId: user.id, expiresAt } });

      return {
        sessionToken: session.token,
        expiresAt: expiresAt.toISOString(),
        user: { id: user.id, email: user.email } satisfies AuthUser,
        redirectTo: login.redirectTo,
      };
    });
  }

  async userFromSession(token: string): Promise<AuthUser | null> {
    const session = await this.prisma.session.findUnique({
      where: { tokenHash: hashToken(token) },
      include: { user: true },
    });
    if (!session || session.expiresAt <= new Date()) return null;
    return { id: session.user.id, email: session.user.email };
  }

  async logout(token: string) {
    await this.prisma.session.deleteMany({ where: { tokenHash: hashToken(token) } });
  }
}
