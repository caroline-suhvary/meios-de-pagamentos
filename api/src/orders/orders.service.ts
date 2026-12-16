import { ConflictException, Injectable, Logger, NotFoundException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import { randomBytes } from "node:crypto";
import { PrismaService } from "../prisma/prisma.service.js";
import { PaymentsService } from "../payments/payments.service.js";
import type { AuthUser } from "../auth/auth.service.js";
import type { Prisma } from "../generated/prisma/client.js";

const orderInclude = {
  product: true,
  enrollment: { select: { id: true } },
  ticket: { select: { code: true } },
} satisfies Prisma.OrderInclude;

type OrderRow = Prisma.OrderGetPayload<{ include: typeof orderInclude }>;

export type OrderDto = {
  id: string;
  status: OrderRow["status"];
  provider: OrderRow["provider"];
  method: OrderRow["method"];
  amountCents: number;
  currency: string;
  createdAt: string;
  paidAt: string | null;
  checkoutUrl: string | null;
  /** Pix ainda por pagar: código "copia e cola" e quando vence. */
  pix: { code: string; expiresAt: string } | null;
  product: {
    slug: string;
    type: OrderRow["product"]["type"];
    title: string;
    eventDate: string | null;
    venue: string | null;
    city: string | null;
  };
  courseAccess: boolean;
  ticket: { code: string } | null;
};

function toDto(o: OrderRow): OrderDto {
  return {
    id: o.id,
    status: o.status,
    provider: o.provider,
    method: o.method,
    amountCents: o.amountCents,
    currency: o.currency,
    createdAt: o.createdAt.toISOString(),
    paidAt: o.paidAt?.toISOString() ?? null,
    checkoutUrl: o.status === "PENDING" ? o.checkoutUrl : null,
    pix:
      o.status === "PENDING" && o.pixCode && o.expiresAt
        ? { code: o.pixCode, expiresAt: o.expiresAt.toISOString() }
        : null,
    product: {
      slug: o.product.slug,
      type: o.product.type,
      title: o.productTitle,
      eventDate: o.product.eventDate?.toISOString() ?? null,
      venue: o.product.venue,
      city: o.product.city,
    },
    courseAccess: Boolean(o.enrollment),
    ticket: o.ticket,
  };
}

/** Código curto e difícil de adivinhar, ex.: CC-7KQ2-M9XA-T4 */
function ticketCode() {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const bytes = randomBytes(10);
  const chars = Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
  return `CC-${chars.slice(0, 4)}-${chars.slice(4, 8)}-${chars.slice(8)}`;
}

// Um checkout pendente com menos que isso ainda pode ser reaproveitado
// (o do Stripe vence em 35 minutos e o Pix em 30).
const REUSE_PENDING_MS = 25 * 60 * 1000;

@Injectable()
export class OrdersService {
  private readonly logger = new Logger("Pedidos");
  private readonly webUrl: string;

  constructor(
    private readonly prisma: PrismaService,
    private readonly payments: PaymentsService,
    config: ConfigService,
  ) {
    this.webUrl = (config.get<string>("WEB_URL") ?? "http://localhost:3000").replace(/\/$/, "");
  }

  /** Cria o pedido e o pagamento no provedor. O preço vem do banco, nunca do navegador. */
  async create(user: AuthUser, productSlug: unknown, paymentMethod: unknown) {
    const { gateway, method } = this.payments.forMethod(paymentMethod);
    const product =
      typeof productSlug === "string"
        ? await this.prisma.product.findFirst({ where: { slug: productSlug, active: true } })
        : null;
    if (!product) throw new NotFoundException("Produto não encontrado.");

    if (product.type === "COURSE") {
      const owned = await this.prisma.enrollment.findUnique({
        where: { userId_productId: { userId: user.id, productId: product.id } },
      });
      if (owned) throw new ConflictException("Você já tem esse curso. Ele está em Minhas compras.");
    }
    if (product.type === "TICKET" && product.capacity) {
      const sold = await this.prisma.ticket.count({ where: { productId: product.id } });
      if (sold >= product.capacity) throw new ConflictException("Os ingressos esgotaram.");
    }

    // Clicou duas vezes ou voltou do checkout? Reaproveita o pagamento aberto.
    const open = await this.prisma.order.findFirst({
      where: {
        userId: user.id,
        productId: product.id,
        provider: gateway.id,
        method,
        status: "PENDING",
        checkoutUrl: { not: null },
        createdAt: { gt: new Date(Date.now() - REUSE_PENDING_MS) },
        // Pix: só reaproveita se ainda faltarem uns minutos para vencer.
        OR: [{ expiresAt: null }, { expiresAt: { gt: new Date(Date.now() + 5 * 60 * 1000) } }],
      },
      orderBy: { createdAt: "desc" },
    });
    if (open?.checkoutUrl) return { orderId: open.id, redirectUrl: open.checkoutUrl };

    const order = await this.prisma.order.create({
      data: {
        userId: user.id,
        productId: product.id,
        provider: gateway.id,
        method,
        amountCents: product.priceCents,
        currency: product.currency,
        productTitle: product.title,
      },
    });

    try {
      const checkout = await gateway.createCheckout({
        orderId: order.id,
        title: product.title,
        amountCents: product.priceCents,
        currency: product.currency,
        email: user.email,
        method,
        returnUrl: `${this.webUrl}/pedidos/${order.id}`,
        cancelUrl: `${this.webUrl}/produtos/${product.slug}?cancelado=1`,
      });
      await this.prisma.order.update({
        where: { id: order.id },
        data: {
          providerRef: checkout.providerRef,
          checkoutUrl: checkout.redirectUrl,
          pixCode: checkout.pix?.code ?? null,
          expiresAt: checkout.pix?.expiresAt ?? null,
        },
      });
      this.logger.log(`Pedido ${order.id} criado (${gateway.id}, ${method}, ${product.slug})`);
      return { orderId: order.id, redirectUrl: checkout.redirectUrl };
    } catch (err) {
      await this.prisma.order.update({ where: { id: order.id }, data: { status: "FAILED" } });
      throw err;
    }
  }

  async listMine(user: AuthUser): Promise<OrderDto[]> {
    const pending = await this.prisma.order.findMany({
      where: { userId: user.id, status: "PENDING", providerRef: { not: null } },
      select: { id: true },
    });
    for (const o of pending) await this.syncQuietly(o.id);

    const rows = await this.prisma.order.findMany({
      where: { userId: user.id, status: { not: "FAILED" } },
      include: orderInclude,
      orderBy: { createdAt: "desc" },
    });
    return rows.map(toDto);
  }

  /** Mostra um pedido. Se ainda está pendente, pergunta ao provedor antes. */
  async findMine(user: AuthUser, id: string): Promise<OrderDto> {
    const exists = await this.prisma.order.findFirst({ where: { id, userId: user.id }, select: { id: true } });
    if (!exists) throw new NotFoundException("Pedido não encontrado.");
    await this.syncQuietly(id);
    const row = await this.prisma.order.findUniqueOrThrow({ where: { id }, include: orderInclude });
    return toDto(row);
  }

  /** Consulta o provedor e atualiza o pedido. Usado pela página do pedido e, na etapa 5, pelo webhook. */
  async sync(orderId: string) {
    const order = await this.prisma.order.findUnique({ where: { id: orderId } });
    if (!order || order.status !== "PENDING" || !order.providerRef) return;
    const status = await this.payments.get(order.provider).fetchStatus(order.providerRef, {
      amountCents: order.amountCents,
      currency: order.currency,
    });
    if (status === "paid") await this.markPaid(order.id);
    if (status === "expired") {
      await this.prisma.order.updateMany({ where: { id: order.id, status: "PENDING" }, data: { status: "EXPIRED" } });
    }
  }

  private async syncQuietly(orderId: string) {
    try {
      await this.sync(orderId);
    } catch (err) {
      // Sem resposta do provedor, o pedido continua pendente e dá pra tentar de novo.
      this.logger.warn(`Não consegui consultar o pedido ${orderId}: ${err instanceof Error ? err.message : err}`);
    }
  }

  /**
   * Marca como pago e entrega o produto, tudo numa transação.
   * Idempotente: se rodar duas vezes (página + webhook, dois cliques), só a
   * primeira muda o status e só ela entrega.
   */
  async markPaid(orderId: string): Promise<boolean> {
    const delivered = await this.prisma.$transaction(async (tx) => {
      const { count } = await tx.order.updateMany({
        where: { id: orderId, status: { not: "PAID" } },
        data: { status: "PAID", paidAt: new Date() },
      });
      if (count === 0) return false;

      const order = await tx.order.findUniqueOrThrow({ where: { id: orderId }, include: { product: true } });
      if (order.product.type === "COURSE") {
        await tx.enrollment.upsert({
          where: { userId_productId: { userId: order.userId, productId: order.productId } },
          create: { userId: order.userId, productId: order.productId, orderId: order.id },
          update: {},
        });
      } else {
        await tx.ticket.create({
          data: { code: ticketCode(), userId: order.userId, productId: order.productId, orderId: order.id },
        });
      }
      return true;
    });
    if (delivered) this.logger.log(`Pedido ${orderId} pago e entregue`);
    return delivered;
  }

  /** Conteúdo do curso, só para quem comprou. */
  async course(user: AuthUser, slug: string) {
    const enrollment = await this.prisma.enrollment.findFirst({
      where: { userId: user.id, product: { slug } },
      include: { product: true },
    });
    if (!enrollment) throw new NotFoundException("Você ainda não tem acesso a esse curso.");
    const p = enrollment.product;
    const total = p.lessonsCount ?? 0;
    const perLesson = total && p.durationMinutes ? Math.round(p.durationMinutes / total) : null;
    return {
      slug: p.slug,
      title: p.title,
      summary: p.summary,
      instructor: p.instructor,
      since: enrollment.createdAt.toISOString(),
      lessons: Array.from({ length: total }, (_, i) => ({
        number: i + 1,
        title: `Aula ${i + 1}`,
        minutes: perLesson,
      })),
    };
  }
}
