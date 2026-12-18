import { BadGatewayException, BadRequestException, Injectable, Logger, ServiceUnavailableException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import Stripe from "stripe";
import type {
  CheckoutInput,
  CheckoutResult,
  ExpectedAmount,
  PaymentGateway,
  ProviderStatus,
} from "./payment-provider.js";

/** Quanto tempo a pessoa tem para pagar o Pix depois de gerar o código. */
const PIX_EXPIRES_SECONDS = 30 * 60;

@Injectable()
export class StripeGateway implements PaymentGateway {
  readonly id = "STRIPE" as const;
  readonly methods = ["CARD", "PIX"] as const;
  private readonly logger = new Logger("Stripe");
  private readonly client: Stripe | null;
  private readonly webhookSecret: string;

  constructor(config: ConfigService) {
    const key = config.get<string>("STRIPE_SECRET_KEY")?.trim();
    this.client = key ? new Stripe(key) : null;
    this.webhookSecret = (config.get<string>("STRIPE_WEBHOOK_SECRET") ?? "").trim();
    if (key && !key.startsWith("sk_test_")) {
      this.logger.warn("STRIPE_SECRET_KEY não é uma chave de teste (sk_test_). Cuidado: cobranças reais!");
    }
  }

  private stripe(): Stripe {
    if (!this.client) {
      throw new ServiceUnavailableException(
        "Pagamento com o Stripe ainda não configurado: coloque STRIPE_SECRET_KEY no api/.env e reinicie a API.",
      );
    }
    return this.client;
  }

  async createCheckout(input: CheckoutInput): Promise<CheckoutResult> {
    const pix = input.method === "PIX";
    try {
      const session = await this.stripe().checkout.sessions.create(
        {
          mode: "payment",
          // Uma forma de pagamento por pedido: só cartão ou só Pix.
          // O Pix precisa estar ativado no painel do Stripe e o preço em reais.
          allowed_payment_method_types: [pix ? "pix" : "card"],
          ...(pix ? { payment_method_options: { pix: { expires_after_seconds: PIX_EXPIRES_SECONDS } } } : {}),
          line_items: [
            {
              quantity: 1,
              price_data: {
                currency: input.currency.toLowerCase(),
                unit_amount: input.amountCents,
                product_data: { name: input.title },
              },
            },
          ],
          customer_email: input.email,
          client_reference_id: input.orderId,
          metadata: { orderId: input.orderId },
          success_url: input.returnUrl,
          cancel_url: input.cancelUrl,
          locale: "pt-BR",
          // O Stripe exige no mínimo 30 minutos. Usamos 35 de folga, porque o
          // relógio do computador e o do Stripe nunca batem exatamente.
          expires_at: Math.floor(Date.now() / 1000) + 35 * 60,
        },
        // Se a mesma chamada for repetida, o Stripe devolve a mesma sessão.
        { idempotencyKey: `checkout-${input.orderId}` },
      );
      if (!session.url) throw new Error("O Stripe não devolveu a página de pagamento.");
      return { providerRef: session.id, redirectUrl: session.url };
    } catch (err) {
      throw this.translate(err, pix);
    }
  }

  async fetchStatus(providerRef: string, expected: ExpectedAmount): Promise<ProviderStatus> {
    try {
      const session = await this.stripe().checkout.sessions.retrieve(providerRef, {
        expand: ["payment_intent"],
      });
      if (session.payment_status === "paid") {
        // Antes de entregar, confere se o valor bate com o do pedido.
        const sameAmount =
          session.amount_total === expected.amountCents &&
          session.currency?.toLowerCase() === expected.currency.toLowerCase();
        if (!sameAmount) {
          this.logger.error(
            `Sessão ${providerRef}: valor pago (${session.amount_total} ${session.currency}) diferente do esperado. Não vou liberar.`,
          );
          return "pending";
        }
        return "paid";
      }
      if (session.status === "expired") return "expired";
      if (session.status === "complete") {
        // Pix: a pessoa gerou o código no Stripe, mas ainda não pagou
        // (payment_status "unpaid"). Se o Pix venceu, o pagamento é cancelado
        // e essa sessão não aceita mais pagamento.
        const intent = typeof session.payment_intent === "object" ? session.payment_intent : null;
        if (intent && (intent.status === "canceled" || intent.status === "requires_payment_method")) {
          return "expired";
        }
      }
      return "pending";
    } catch (err) {
      throw this.translate(err, false);
    }
  }

  /**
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

  private translate(err: unknown, pix: boolean) {
    if (err instanceof ServiceUnavailableException) return err;
    const message = err instanceof Error ? err.message : String(err);
    this.logger.error(message);
    if (pix && /pix|payment method|activated|eligible/i.test(message)) {
      return new BadGatewayException(
        "O Stripe não aceitou o Pix. Ative o Pix no painel do Stripe (em modo de teste): " +
          `Configurações → Métodos de pagamento → Pix. Resposta do Stripe: ${message}`,
      );
    }
    return new BadGatewayException(`O Stripe recusou o pedido: ${message}`);
  }
}
