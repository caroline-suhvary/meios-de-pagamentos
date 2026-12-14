import { BadRequestException, Injectable } from "@nestjs/common";
import type { PaymentGateway, ProviderId } from "./payment-provider.js";
import { StripeGateway } from "./stripe.gateway.js";

/** Escolhe o provedor certo para cada pedido. */
@Injectable()
export class PaymentsService {
  private readonly gateways: Map<ProviderId, PaymentGateway>;

  constructor(stripe: StripeGateway) {
    this.gateways = new Map<ProviderId, PaymentGateway>([[stripe.id, stripe]]);
  }

  get(id: unknown): PaymentGateway {
    const gateway = typeof id === "string" ? this.gateways.get(id as ProviderId) : undefined;
    if (!gateway) throw new BadRequestException("Forma de pagamento não disponível.");
    return gateway;
  }
}
