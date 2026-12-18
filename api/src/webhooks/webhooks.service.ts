import { Injectable, Logger } from "@nestjs/common";
import type Stripe from "stripe";
import { PrismaService } from "../prisma/prisma.service.js";
import { OrdersService } from "../orders/orders.service.js";

/**
 * Eventos do Checkout que mudam um pedido:
 * - completed: a pessoa terminou o checkout. Cartão já vem pago; Pix ainda não.
 * - async_payment_succeeded: o Pix foi pago.
 * - async_payment_failed: o Pix venceu sem pagamento.
 * - expired: a página de pagamento venceu.
 */
const CHECKOUT_EVENTS = new Set<string>([
  "checkout.session.completed",
  "checkout.session.async_payment_succeeded",
  "checkout.session.async_payment_failed",
  "checkout.session.expired",
]);

export type WebhookResult = { received: true; result: "processed" | "duplicate" | "ignored" };

@Injectable()
export class WebhooksService {
  private readonly logger = new Logger("Webhook");

  constructor(
    private readonly prisma: PrismaService,
    private readonly orders: OrdersService,
  ) {}

  async handleStripe(event: Stripe.Event): Promise<WebhookResult> {
    if (!CHECKOUT_EVENTS.has(event.type)) {
      return { received: true, result: "ignored" };
    }

    // Já recebemos esse aviso? O Stripe reenvia até receber 200, então o
    // mesmo evento pode chegar mais de uma vez. O id é a chave primária:
    // se já existe, nada é gravado e count volta 0.
    const { count } = await this.prisma.webhookEvent.createMany({
      data: [{ id: event.id, provider: "STRIPE", type: event.type }],
      skipDuplicates: true,
    });
    if (count === 0) {
      this.logger.log(`${event.type} ${event.id}: repetido, ignorei`);
      return { received: true, result: "duplicate" };
    }

    const session = event.data.object as Stripe.Checkout.Session;
    try {
      const order = await this.prisma.order.findUnique({
        where: { providerRef: session.id },
        select: { id: true },
      });
      if (!order) {
        // Pode ser de outro projeto na mesma conta do Stripe.
        this.logger.warn(`${event.type} ${event.id}: sessão ${session.id} não é de nenhum pedido daqui`);
        return { received: true, result: "ignored" };
      }
      // Não confia no conteúdo do aviso: pergunta de novo ao Stripe, confere
      // o valor e só então entrega. É a mesma rotina do botão "Já paguei".
      await this.orders.sync(order.id);
      this.logger.log(`${event.type} ${event.id}: pedido ${order.id} atualizado`);
      return { received: true, result: "processed" };
    } catch (err) {
      // Deu erro? Apaga o registro e responde erro, para o Stripe tentar de novo.
      await this.prisma.webhookEvent.delete({ where: { id: event.id } }).catch(() => undefined);
      throw err;
    }
  }
}
