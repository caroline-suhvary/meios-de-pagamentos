#!/usr/bin/env python3
"""
Checkout Cursos - etapa 5: webhook do Stripe + pronto para a Vercel.

Rode na pasta principal do projeto (a que tem api/ e web/):

    python setup_etapa5.py

O que muda:
- Tabela WebhookEvent no schema (avisos já recebidos).
- Rota POST /webhooks/stripe na API, com conferência da assinatura.
- main.ts com rawBody (o Stripe assina o corpo exatamente como chegou).
- package.json da API: script "postinstall": "prisma generate" (para a Vercel).
- README com as etapas 5 e publicação; .gitignore com .vercel.

Não mexe em .env, .env.local nem no front. Arquivos alterados ganham uma
cópia .bak-etapa5.
"""
import json
import sys
from pathlib import Path

NEW = {'api/src/webhooks/webhooks.module.ts': 'import { Module } from "@nestjs/common";\nimport { OrdersModule } from "../orders/orders.module.js";\nimport { PaymentsModule } from "../payments/payments.module.js";\nimport { WebhooksController } from "./webhooks.controller.js";\nimport { WebhooksService } from "./webhooks.service.js";\n\n@Module({\n  imports: [OrdersModule, PaymentsModule],\n  controllers: [WebhooksController],\n  providers: [WebhooksService],\n})\nexport class WebhooksModule {}\n', 'api/src/webhooks/webhooks.controller.ts': 'import { BadRequestException, Controller, Headers, HttpCode, Post, Req } from "@nestjs/common";\nimport type { RawBodyRequest } from "@nestjs/common";\nimport type { Request } from "express";\nimport { StripeGateway } from "../payments/stripe.gateway.js";\nimport { WebhooksService } from "./webhooks.service.js";\n\n/**\n * Endereço que o Stripe chama quando algo acontece com um pagamento.\n * Não usa login: quem prova a origem é a assinatura do aviso.\n */\n@Controller("webhooks")\nexport class WebhooksController {\n  constructor(\n    private readonly stripe: StripeGateway,\n    private readonly webhooks: WebhooksService,\n  ) {}\n\n  @Post("stripe")\n  @HttpCode(200)\n  async stripeWebhook(@Req() req: RawBodyRequest<Request>, @Headers("stripe-signature") signature?: string) {\n    if (!req.rawBody) throw new BadRequestException("Corpo do aviso vazio.");\n    const event = this.stripe.verifyWebhook(req.rawBody, signature);\n    return this.webhooks.handleStripe(event);\n  }\n}\n', 'api/src/webhooks/webhooks.service.ts': 'import { Injectable, Logger } from "@nestjs/common";\nimport type Stripe from "stripe";\nimport { PrismaService } from "../prisma/prisma.service.js";\nimport { OrdersService } from "../orders/orders.service.js";\n\n/**\n * Eventos do Checkout que mudam um pedido:\n * - completed: a pessoa terminou o checkout. Cartão já vem pago; Pix ainda não.\n * - async_payment_succeeded: o Pix foi pago.\n * - async_payment_failed: o Pix venceu sem pagamento.\n * - expired: a página de pagamento venceu.\n */\nconst CHECKOUT_EVENTS = new Set<string>([\n  "checkout.session.completed",\n  "checkout.session.async_payment_succeeded",\n  "checkout.session.async_payment_failed",\n  "checkout.session.expired",\n]);\n\nexport type WebhookResult = { received: true; result: "processed" | "duplicate" | "ignored" };\n\n@Injectable()\nexport class WebhooksService {\n  private readonly logger = new Logger("Webhook");\n\n  constructor(\n    private readonly prisma: PrismaService,\n    private readonly orders: OrdersService,\n  ) {}\n\n  async handleStripe(event: Stripe.Event): Promise<WebhookResult> {\n    if (!CHECKOUT_EVENTS.has(event.type)) {\n      return { received: true, result: "ignored" };\n    }\n\n    // Já recebemos esse aviso? O Stripe reenvia até receber 200, então o\n    // mesmo evento pode chegar mais de uma vez. O id é a chave primária:\n    // se já existe, nada é gravado e count volta 0.\n    const { count } = await this.prisma.webhookEvent.createMany({\n      data: [{ id: event.id, provider: "STRIPE", type: event.type }],\n      skipDuplicates: true,\n    });\n    if (count === 0) {\n      this.logger.log(`${event.type} ${event.id}: repetido, ignorei`);\n      return { received: true, result: "duplicate" };\n    }\n\n    const session = event.data.object as Stripe.Checkout.Session;\n    try {\n      const order = await this.prisma.order.findUnique({\n        where: { providerRef: session.id },\n        select: { id: true },\n      });\n      if (!order) {\n        // Pode ser de outro projeto na mesma conta do Stripe.\n        this.logger.warn(`${event.type} ${event.id}: sessão ${session.id} não é de nenhum pedido daqui`);\n        return { received: true, result: "ignored" };\n      }\n      // Não confia no conteúdo do aviso: pergunta de novo ao Stripe, confere\n      // o valor e só então entrega. É a mesma rotina do botão "Já paguei".\n      await this.orders.sync(order.id);\n      this.logger.log(`${event.type} ${event.id}: pedido ${order.id} atualizado`);\n      return { received: true, result: "processed" };\n    } catch (err) {\n      // Deu erro? Apaga o registro e responde erro, para o Stripe tentar de novo.\n      await this.prisma.webhookEvent.delete({ where: { id: event.id } }).catch(() => undefined);\n      throw err;\n    }\n  }\n}\n'}
README_ADD = '\n## Etapa 5: webhook do Stripe\n\nAté a etapa 4b, quem perguntava "já pagou?" era o nosso site. Com o webhook,\no Stripe avisa a API sozinho: um `POST /webhooks/stripe` a cada evento.\n\n- **Assinatura**: o aviso chega com o cabeçalho `Stripe-Signature`. A API\n  confere com o segredo `STRIPE_WEBHOOK_SECRET` (`whsec_...`) usando o corpo\n  exatamente como chegou (`rawBody: true` no `main.ts`). Aviso sem assinatura\n  válida recebe 400.\n- **Eventos tratados**: `checkout.session.completed` (cartão já vem pago, Pix\n  ainda não), `checkout.session.async_payment_succeeded` (Pix pago),\n  `checkout.session.async_payment_failed` (Pix venceu) e\n  `checkout.session.expired`. O resto recebe 200 e é ignorado.\n- **Avisos repetidos**: o Stripe reenvia até receber 200. O id de cada evento\n  fica na tabela `WebhookEvent` (chave primária), e um evento repetido é\n  ignorado. Se o processamento falhar, o registro é apagado e a API responde\n  erro, para o Stripe tentar de novo.\n- **Sem confiar no aviso**: a API não usa o valor que vem no aviso. Ela\n  pergunta de novo ao Stripe e confere o valor, na mesma rotina do botão\n  "Já paguei" (`OrdersService.sync`). A consulta continua como plano B.\n\n### Testar no computador (opcional)\n\nInstale o [Stripe CLI](https://github.com/stripe/stripe-cli/releases), faça\n`stripe login` e deixe aberto:\n\n```bash\nstripe listen --forward-to localhost:3002/webhooks/stripe --events checkout.session.completed,checkout.session.async_payment_succeeded,checkout.session.async_payment_failed,checkout.session.expired\n```\n\nEle mostra um `whsec_...`: coloque em `STRIPE_WEBHOOK_SECRET` no `api/.env` e\nreinicie a API.\n\n## Publicação (Vercel + Neon)\n\nDois projetos na Vercel, do mesmo repositório:\n\n| Projeto | Root Directory | Preset |\n|---|---|---|\n| API | `api` | NestJS (detectado sozinho) |\n| Site | `web` | Next.js |\n\n- A API vira uma função da Vercel. O `postinstall` roda `prisma generate`,\n  porque o Prisma Client (`src/generated`) não vai para o Git.\n- As migrations rodam do computador (`npx prisma migrate deploy`), no mesmo\n  banco do Neon.\n- Na Vercel, use a URL **com pooling** do Neon (o host tem `-pooler`). No\n  computador, para as migrations, a URL direta.\n\nVariáveis da API: `DATABASE_URL`, `WEB_URL`, `STRIPE_SECRET_KEY`,\n`STRIPE_WEBHOOK_SECRET`, `PIX_PROVIDER` e, se usar, `RESEND_API_KEY` e\n`EMAIL_FROM`. Variável do site: `API_URL`.\n\nWebhook online: no painel do Stripe (modo de teste), crie um destino de\nwebhook para `https://<api>.vercel.app/webhooks/stripe` com os quatro\neventos acima. O `whsec_` desse destino é diferente do Stripe CLI.\n'

SCHEMA_MARKER = "model WebhookEvent"
SCHEMA_ADD = '''
// ---------------------------------------------------------------- Webhooks (etapa 5)

/// Cada aviso que um provedor mandou. Guardar o id do evento evita
/// processar o mesmo aviso duas vezes (o Stripe reenvia quando não recebe 200).
model WebhookEvent {
  /// Id do evento no provedor (no Stripe, evt_...).
  id         String          @id
  provider   PaymentProvider
  type       String
  receivedAt DateTime        @default(now())
}
'''

MAIN_OLD = "const app = await NestFactory.create(AppModule);"
MAIN_NEW = ("// rawBody: o webhook do Stripe precisa do corpo exatamente como chegou\n"
            "  // para conferir a assinatura.\n"
            "  const app = await NestFactory.create(AppModule, { rawBody: true });")

APP_PAIRS = [
    ('import { HealthController }', 'import { WebhooksModule } from "./webhooks/webhooks.module.js";\nimport { HealthController }'),
    ("OrdersModule],", "OrdersModule, WebhooksModule],"),
]

PAY_PAIRS = [("exports: [PaymentsService],", "exports: [PaymentsService, StripeGateway],")]

STRIPE_PAIRS = [
    ("import { BadGatewayException, Injectable,", "import { BadGatewayException, BadRequestException, Injectable,"),
    ("  private readonly client: Stripe | null;\n",
     "  private readonly client: Stripe | null;\n  private readonly webhookSecret: string;\n"),
    ("    this.client = key ? new Stripe(key) : null;\n",
     "    this.client = key ? new Stripe(key) : null;\n"
     "    this.webhookSecret = (config.get<string>(\"STRIPE_WEBHOOK_SECRET\") ?? \"\").trim();\n"),
    ("  private translate(", '''  /**
   * Confere se o aviso veio mesmo do Stripe (assinatura no cabeçalho
   * Stripe-Signature, feita com o segredo whsec_) e devolve o evento.
   * Precisa do corpo exatamente como chegou: qualquer espaço a mais muda a assinatura.
   */
  verifyWebhook(rawBody: Buffer, signature: string | undefined): Stripe.Event {
    if (!this.webhookSecret) {
      throw new ServiceUnavailableException(
        "Webhook do Stripe não configurado: coloque STRIPE_WEBHOOK_SECRET (whsec_...) no api/.env e reinicie a API.",
      );
    }
    if (!signature) throw new BadRequestException("Falta o cabeçalho Stripe-Signature.");
    try {
      return this.stripe().webhooks.constructEvent(rawBody, signature, this.webhookSecret);
    } catch (err) {
      this.logger.warn(`Aviso recusado: assinatura inválida (${err instanceof Error ? err.message : err})`);
      throw new BadRequestException("Assinatura do webhook inválida.");
    }
  }

  private translate('''),
]

README_LIST_OLD = "5. Webhooks locais (Stripe CLI e ngrok)\n6. Publicação"
README_LIST_NEW = "4b. Pix pelo Stripe (o Mercado Pago fica guardado)\n5. Webhook do Stripe e publicação na Vercel"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def save(path: Path, text: str) -> None:
    if path.exists():
        bak = path.with_name(path.name + ".bak-etapa5")
        if not bak.exists():
            bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def patch(root: Path, rel: str, pairs, done_marker: str) -> bool:
    path = root / rel
    if not path.exists():
        print(f"  !!  {rel} não encontrado")
        return False
    text = read(path)
    if done_marker in text:
        print(f"  --  {rel} já estava atualizado")
        return True
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  !!  {rel}: não achei o trecho que eu precisava trocar. Me mande esse arquivo.")
            return False
        text = text.replace(old, new, 1)
    save(path, text)
    print(f"  ok  {rel}")
    return True


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(args[0] if args else ".").resolve()
    api = root / "api"
    if not (api / "prisma" / "schema.prisma").exists() or not (root / "web").exists():
        print(f"Não achei as pastas api/ e web/ em {root}. Rode na pasta principal do projeto.")
        sys.exit(1)
    if "enum PaymentMethod" not in read(api / "prisma" / "schema.prisma"):
        print("Não achei a etapa 4b (enum PaymentMethod no schema). Rode o setup_etapa4b.py antes.")
        sys.exit(1)

    print(f"Atualizando {root}\n\nAPI")
    ok = True
    schema = api / "prisma" / "schema.prisma"
    text = read(schema)
    if SCHEMA_MARKER in text:
        print("  --  api/prisma/schema.prisma já estava atualizado")
    else:
        save(schema, text.rstrip("\n") + "\n" + SCHEMA_ADD)
        print("  ok  api/prisma/schema.prisma")

    ok &= patch(root, "api/src/main.ts", [(MAIN_OLD, MAIN_NEW)], "rawBody: true")
    ok &= patch(root, "api/src/payments/stripe.gateway.ts", STRIPE_PAIRS, "verifyWebhook")
    ok &= patch(root, "api/src/payments/payments.module.ts", PAY_PAIRS, "exports: [PaymentsService, StripeGateway]")
    ok &= patch(root, "api/src/app.module.ts", APP_PAIRS, "WebhooksModule")
    if not ok:
        sys.exit(1)

    for rel, content in NEW.items():
        path = root / rel
        if path.exists() and read(path) == content:
            print(f"  --  {rel} já estava atualizado")
            continue
        save(path, content)
        print(f"  ok  {rel}")

    pkg_path = api / "package.json"
    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    scripts = pkg.setdefault("scripts", {})
    if scripts.get("postinstall") == "prisma generate":
        print("  --  api/package.json já estava atualizado")
    elif "postinstall" in scripts:
        print(f"  !!  api/package.json já tem um postinstall ({scripts['postinstall']}). Não mexi; acrescente 'prisma generate' nele.")
    else:
        scripts["postinstall"] = "prisma generate"
        save(pkg_path, json.dumps(pkg, indent=2, ensure_ascii=False) + "\n")
        print("  ok  api/package.json (postinstall: prisma generate)")

    env_example = api / ".env.example"
    if env_example.exists() and "STRIPE_WEBHOOK_SECRET" not in read(env_example):
        env_example.write_text(read(env_example).rstrip("\n") +
            "\n\n# Webhook do Stripe (etapa 5): o whsec_ do Stripe CLI ou do painel\nSTRIPE_WEBHOOK_SECRET=\n",
            encoding="utf-8", newline="\n")
        print("  ok  api/.env.example")

    print("\nProjeto")
    gi = root / ".gitignore"
    gtext = read(gi) if gi.exists() else ""
    if ".vercel" in gtext and "*.bak-etapa5" in gtext:
        print("  --  .gitignore já estava atualizado")
    else:
        add = [l for l in (".vercel", "*.bak-etapa4b", "*.bak-etapa5") if l not in gtext.split("\n")]
        gi.write_text(gtext.rstrip("\n") + "\n" + "\n".join(add) + "\n", encoding="utf-8", newline="\n")
        print("  ok  .gitignore")

    readme = root / "README.md"
    if readme.exists():
        rtext = read(readme)
        if "## Etapa 5: webhook do Stripe" in rtext:
            print("  --  README.md já estava atualizado")
        else:
            rtext = rtext.replace(README_LIST_OLD, README_LIST_NEW, 1)
            save(readme, rtext.rstrip("\n") + "\n" + README_ADD)
            print("  ok  README.md")

    print("""
Pronto. Agora, dentro de api/ (com a API parada):

  npx prisma migrate dev --name webhooks
  npx prisma generate
  npm run start:dev
""")


if __name__ == "__main__":
    main()
