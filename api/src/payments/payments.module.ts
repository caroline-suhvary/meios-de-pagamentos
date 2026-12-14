import { Module } from "@nestjs/common";
import { PaymentsService } from "./payments.service.js";
import { StripeGateway } from "./stripe.gateway.js";

@Module({
  providers: [PaymentsService, StripeGateway],
  exports: [PaymentsService],
})
export class PaymentsModule {}
