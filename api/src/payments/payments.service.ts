import { BadRequestException, Injectable, Logger } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import type { PaymentGateway, PaymentMethod, ProviderId } from "./payment-provider.js";
import { MercadoPagoGateway } from "./mercadopago.gateway.js";
import { StripeGateway } from "./stripe.gateway.js";

const METHODS: readonly PaymentMethod[] = ["CARD", "PIX"];

/**
 * Escolhe o provedor de cada pedido.
 * Cartão vai sempre para o Stripe. O Pix vai para quem estiver em
 * PIX_PROVIDER no api/.env: STRIPE (padrão) ou MERCADO_PAGO.
 */
@Injectable()
export class PaymentsService {
  private readonly logger = new Logger("Pagamentos");
  private readonly gateways: Map<ProviderId, PaymentGateway>;
  private readonly pixProvider: ProviderId;

  constructor(stripe: StripeGateway, mercadoPago: MercadoPagoGateway, config: ConfigService) {
    this.gateways = new Map<ProviderId, PaymentGateway>([
      [stripe.id, stripe],
      [mercadoPago.id, mercadoPago],
    ]);
    const pix = (config.get<string>("PIX_PROVIDER") ?? "").trim().toUpperCase();
    this.pixProvider = pix === "MERCADO_PAGO" ? "MERCADO_PAGO" : "STRIPE";
    this.logger.log(`Pix pelo ${this.pixProvider === "STRIPE" ? "Stripe" : "Mercado Pago"}`);
  }

  /** Provedor de um pedido que já existe (para consultar o status). */
  get(id: unknown): PaymentGateway {
    const gateway = typeof id === "string" ? this.gateways.get(id as ProviderId) : undefined;
    if (!gateway) throw new BadRequestException("Forma de pagamento não disponível.");
    return gateway;
  }

  /** Provedor para um pedido novo, pela forma de pagamento escolhida. */
  forMethod(method: unknown): { gateway: PaymentGateway; method: PaymentMethod } {
    if (typeof method !== "string" || !METHODS.includes(method as PaymentMethod)) {
      throw new BadRequestException("Escolha uma forma de pagamento.");
    }
    const m = method as PaymentMethod;
    const gateway = this.get(m === "CARD" ? "STRIPE" : this.pixProvider);
    if (!gateway.methods.includes(m)) throw new BadRequestException("Forma de pagamento não disponível.");
    return { gateway, method: m };
  }
}
