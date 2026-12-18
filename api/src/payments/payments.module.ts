import { Module } from "@nestjs/common";
import { PaymentsService } from "./payments.service.js";
import { MercadoPagoGateway } from "./mercadopago.gateway.js";
import { StripeGateway } from "./stripe.gateway.js";

@Module({
  providers: [PaymentsService, StripeGateway, MercadoPagoGateway],
  exports: [PaymentsService, StripeGateway],
})
export class PaymentsModule {}
