import { BadRequestException, Controller, Headers, HttpCode, Post, Req } from "@nestjs/common";
import type { RawBodyRequest } from "@nestjs/common";
import type { Request } from "express";
import { StripeGateway } from "../payments/stripe.gateway.js";
import { WebhooksService } from "./webhooks.service.js";

/**
 * Endereço que o Stripe chama quando algo acontece com um pagamento.
 * Não usa login: quem prova a origem é a assinatura do aviso.
 */
@Controller("webhooks")
export class WebhooksController {
  constructor(
    private readonly stripe: StripeGateway,
    private readonly webhooks: WebhooksService,
  ) {}

  @Post("stripe")
  @HttpCode(200)
  async stripeWebhook(@Req() req: RawBodyRequest<Request>, @Headers("stripe-signature") signature?: string) {
    if (!req.rawBody) throw new BadRequestException("Corpo do aviso vazio.");
    const event = this.stripe.verifyWebhook(req.rawBody, signature);
    return this.webhooks.handleStripe(event);
  }
}
