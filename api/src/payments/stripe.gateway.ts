import {
  BadGatewayException,
  Injectable,
  Logger,
  ServiceUnavailableException,
} from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import Stripe from "stripe";
import type {
  CheckoutInput,
  CheckoutResult,
  PaymentGateway,
  ProviderStatus,
} from "./payment-provider.js";

@Injectable()
export class StripeGateway implements PaymentGateway {
  readonly id = "STRIPE" as const;
  private readonly logger = new Logger("Stripe");
  private readonly client: Stripe | null;

  constructor(config: ConfigService) {
    const key = config.get<string>("STRIPE_SECRET_KEY")?.trim();
    this.client = key ? new Stripe(key) : null;
    if (key && !key.startsWith("sk_test_")) {
      this.logger.warn(
        "STRIPE_SECRET_KEY não é uma chave de teste (sk_test_). Cuidado: cobranças reais!",
      );
    }
  }

  private stripe(): Stripe {
    if (!this.client) {
      throw new ServiceUnavailableException(
        "Pagamento com cartão ainda não configurado: coloque STRIPE_SECRET_KEY no api/.env e reinicie a API.",
      );
    }
    return this.client;
  }

  async createCheckout(input: CheckoutInput): Promise<CheckoutResult> {
    try {
      const session = await this.stripe().checkout.sessions.create(
        {
          mode: "payment",
          // Só cartão aqui: o Pix vem pelo Mercado Pago (etapa 4).
          allowed_payment_method_types: ["card"],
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
          // O mínimo que o Stripe aceita: 30 minutos.
          expires_at: Math.floor(Date.now() / 1000) + 35 * 60,
        },
        // Se a mesma chamada for repetida, o Stripe devolve a mesma sessão.
        { idempotencyKey: `checkout-${input.orderId}` },
      );
      if (!session.url)
        throw new Error("O Stripe não devolveu a página de pagamento.");
      return { providerRef: session.id, redirectUrl: session.url };
    } catch (err) {
      throw this.translate(err);
    }
  }

  async fetchStatus(providerRef: string): Promise<ProviderStatus> {
    try {
      const session =
        await this.stripe().checkout.sessions.retrieve(providerRef);
      if (
        session.payment_status === "paid" ||
        session.payment_status === "no_payment_required"
      )
        return "paid";
      if (session.status === "expired") return "expired";
      return "pending";
    } catch (err) {
      throw this.translate(err);
    }
  }

  private translate(err: unknown) {
    if (err instanceof ServiceUnavailableException) return err;
    const message = err instanceof Error ? err.message : String(err);
    this.logger.error(message);
    return new BadGatewayException(`O Stripe recusou o pedido: ${message}`);
  }
}
