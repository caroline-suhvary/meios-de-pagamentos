#!/usr/bin/env python3
"""
Etapa 3 - Pagamento com cartão (Stripe, modo de teste)

Rode na pasta principal do projeto (a que tem as pastas api/ e web/):
  python setup_etapa3.py
ou indique o caminho:
  python setup_etapa3.py C:/caminho/do/projeto

O que faz:
  - api/: tabelas Order, Enrollment e Ticket; gateway de pagamento com o Stripe
          como primeiro provedor (o Mercado Pago entra na etapa 4)
          POST /orders, GET /orders, GET /orders/:id, GET /library/courses/:slug
  - web/: botão Comprar de verdade, página do pedido (/pedidos/[id]) com
          "Já paguei, verificar agora", Minhas compras com cursos, ingressos
          (QR code) e histórico, e a área do curso (/meus-cursos/[slug])

Não mexe em .env, .env.local nem package.json (os pacotes novos você instala
com npm, veja as instruções no final).
Antes de trocar um arquivo, guarda uma cópia com final .bak-etapa2.
"""
import sys
from pathlib import Path

NEW = {}
BAK = ".bak-etapa2"

# =============================================================== API
SCHEMA_ADDITION = r'''
// ---------------------------------------------------------------- Pagamentos (etapa 3)

enum OrderStatus {
  PENDING  // esperando o pagamento
  PAID     // confirmado pelo provedor
  EXPIRED  // o checkout venceu sem pagamento
  FAILED   // não deu pra criar o pagamento
}

enum PaymentProvider {
  STRIPE
  MERCADO_PAGO
}

/// Um pedido = uma tentativa de compra de um produto.
/// Preço e título são copiados do produto na hora da compra.
model Order {
  id           String          @id @default(cuid())
  userId       String
  user         User            @relation(fields: [userId], references: [id], onDelete: Cascade)
  productId    String
  product      Product         @relation(fields: [productId], references: [id])
  status       OrderStatus     @default(PENDING)
  provider     PaymentProvider
  /// Id do pagamento no provedor (no Stripe, o id da Checkout Session).
  providerRef  String?         @unique
  checkoutUrl  String?
  amountCents  Int
  currency     String
  productTitle String
  paidAt       DateTime?
  createdAt    DateTime        @default(now())
  updatedAt    DateTime        @updatedAt

  enrollment Enrollment?
  ticket     Ticket?

  @@index([userId, createdAt])
}

/// Acesso a um curso. Uma pessoa tem no máximo um acesso por curso.
model Enrollment {
  id        String   @id @default(cuid())
  userId    String
  user      User     @relation(fields: [userId], references: [id], onDelete: Cascade)
  productId String
  product   Product  @relation(fields: [productId], references: [id])
  orderId   String   @unique
  order     Order    @relation(fields: [orderId], references: [id])
  createdAt DateTime @default(now())

  @@unique([userId, productId])
}

/// Ingresso. O código vai dentro do QR code.
model Ticket {
  id        String   @id @default(cuid())
  code      String   @unique
  userId    String
  user      User     @relation(fields: [userId], references: [id], onDelete: Cascade)
  productId String
  product   Product  @relation(fields: [productId], references: [id])
  orderId   String   @unique
  order     Order    @relation(fields: [orderId], references: [id])
  createdAt DateTime @default(now())

  @@index([productId])
}
'''

API_ENV_ADDITION = r'''
# Pagamento com cartão (etapa 3)
# Chave secreta de TESTE do Stripe (começa com sk_test_).
# Pegue em dashboard.stripe.com > Desenvolvedores > Chaves de API.
STRIPE_SECRET_KEY=
'''

NEW["api/src/payments/payment-provider.ts"] = r'''import type { PaymentProvider as ProviderId } from "../generated/prisma/client.js";

export type { ProviderId };

export type CheckoutInput = {
  orderId: string;
  title: string;
  amountCents: number;
  currency: string;
  email: string;
  /** Para onde o provedor manda a pessoa depois de pagar. */
  returnUrl: string;
  /** Para onde vai quem desistir no meio. */
  cancelUrl: string;
};

export type CheckoutResult = {
  /** Id do pagamento no provedor, guardado no pedido. */
  providerRef: string;
  /** Página de pagamento do provedor. */
  redirectUrl: string;
};

export type ProviderStatus = "pending" | "paid" | "expired";

/**
 * O que todo provedor precisa saber fazer. O resto da API só conversa com
 * esta interface, então trocar ou somar provedores não mexe nos pedidos.
 */
export interface PaymentGateway {
  readonly id: ProviderId;
  createCheckout(input: CheckoutInput): Promise<CheckoutResult>;
  /** Pergunta ao provedor como está o pagamento. É a fonte da verdade. */
  fetchStatus(providerRef: string): Promise<ProviderStatus>;
}
'''

NEW["api/src/payments/stripe.gateway.ts"] = r'''import { BadGatewayException, Injectable, Logger, ServiceUnavailableException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import Stripe from "stripe";
import type { CheckoutInput, CheckoutResult, PaymentGateway, ProviderStatus } from "./payment-provider.js";

@Injectable()
export class StripeGateway implements PaymentGateway {
  readonly id = "STRIPE" as const;
  private readonly logger = new Logger("Stripe");
  private readonly client: Stripe | null;

  constructor(config: ConfigService) {
    const key = config.get<string>("STRIPE_SECRET_KEY")?.trim();
    this.client = key ? new Stripe(key) : null;
    if (key && !key.startsWith("sk_test_")) {
      this.logger.warn("STRIPE_SECRET_KEY não é uma chave de teste (sk_test_). Cuidado: cobranças reais!");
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
          expires_at: Math.floor(Date.now() / 1000) + 30 * 60,
        },
        // Se a mesma chamada for repetida, o Stripe devolve a mesma sessão.
        { idempotencyKey: `checkout-${input.orderId}` },
      );
      if (!session.url) throw new Error("O Stripe não devolveu a página de pagamento.");
      return { providerRef: session.id, redirectUrl: session.url };
    } catch (err) {
      throw this.translate(err);
    }
  }

  async fetchStatus(providerRef: string): Promise<ProviderStatus> {
    try {
      const session = await this.stripe().checkout.sessions.retrieve(providerRef);
      if (session.payment_status === "paid" || session.payment_status === "no_payment_required") return "paid";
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
'''

NEW["api/src/payments/payments.service.ts"] = r'''import { BadRequestException, Injectable } from "@nestjs/common";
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
'''

NEW["api/src/payments/payments.module.ts"] = r'''import { Module } from "@nestjs/common";
import { PaymentsService } from "./payments.service.js";
import { StripeGateway } from "./stripe.gateway.js";

@Module({
  providers: [PaymentsService, StripeGateway],
  exports: [PaymentsService],
})
export class PaymentsModule {}
'''

NEW["api/src/orders/orders.service.ts"] = r'''import { ConflictException, Injectable, Logger, NotFoundException } from "@nestjs/common";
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
  amountCents: number;
  currency: string;
  createdAt: string;
  paidAt: string | null;
  checkoutUrl: string | null;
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
    amountCents: o.amountCents,
    currency: o.currency,
    createdAt: o.createdAt.toISOString(),
    paidAt: o.paidAt?.toISOString() ?? null,
    checkoutUrl: o.status === "PENDING" ? o.checkoutUrl : null,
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
// (o do Stripe vence em 30 minutos).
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
  async create(user: AuthUser, productSlug: unknown, providerId: unknown) {
    const gateway = this.payments.get(providerId);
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
        status: "PENDING",
        checkoutUrl: { not: null },
        createdAt: { gt: new Date(Date.now() - REUSE_PENDING_MS) },
      },
      orderBy: { createdAt: "desc" },
    });
    if (open?.checkoutUrl) return { orderId: open.id, redirectUrl: open.checkoutUrl };

    const order = await this.prisma.order.create({
      data: {
        userId: user.id,
        productId: product.id,
        provider: gateway.id,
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
        returnUrl: `${this.webUrl}/pedidos/${order.id}`,
        cancelUrl: `${this.webUrl}/produtos/${product.slug}?cancelado=1`,
      });
      await this.prisma.order.update({
        where: { id: order.id },
        data: { providerRef: checkout.providerRef, checkoutUrl: checkout.redirectUrl },
      });
      this.logger.log(`Pedido ${order.id} criado (${gateway.id}, ${product.slug})`);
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
    const status = await this.payments.get(order.provider).fetchStatus(order.providerRef);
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
'''

NEW["api/src/orders/orders.controller.ts"] = r'''import { Body, Controller, Get, Param, Post, UseGuards } from "@nestjs/common";
import type { AuthUser } from "../auth/auth.service.js";
import { CurrentUser, SessionGuard } from "../auth/session.guard.js";
import { OrdersService } from "./orders.service.js";

@Controller()
@UseGuards(SessionGuard)
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  /** Começa uma compra e devolve a página de pagamento do provedor. */
  @Post("orders")
  create(@CurrentUser() user: AuthUser, @Body() body: { productSlug?: unknown; provider?: unknown }) {
    return this.orders.create(user, body?.productSlug, body?.provider);
  }

  @Get("orders")
  list(@CurrentUser() user: AuthUser) {
    return this.orders.listMine(user);
  }

  /** O botão "Já paguei" chama isto: consulta o provedor e devolve o pedido atualizado. */
  @Get("orders/:id")
  find(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.orders.findMine(user, id);
  }

  @Get("library/courses/:slug")
  course(@CurrentUser() user: AuthUser, @Param("slug") slug: string) {
    return this.orders.course(user, slug);
  }
}
'''

NEW["api/src/orders/orders.module.ts"] = r'''import { Module } from "@nestjs/common";
import { AuthModule } from "../auth/auth.module.js";
import { PaymentsModule } from "../payments/payments.module.js";
import { OrdersController } from "./orders.controller.js";
import { OrdersService } from "./orders.service.js";

@Module({
  imports: [AuthModule, PaymentsModule],
  controllers: [OrdersController],
  providers: [OrdersService],
  exports: [OrdersService],
})
export class OrdersModule {}
'''

# =============================================================== WEB
NEW["web/lib/orders.ts"] = r'''import { API_URL, type ProductType } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

export type OrderStatus = "PENDING" | "PAID" | "EXPIRED" | "FAILED";

export type Order = {
  id: string;
  status: OrderStatus;
  provider: "STRIPE" | "MERCADO_PAGO";
  amountCents: number;
  currency: string;
  createdAt: string;
  paidAt: string | null;
  checkoutUrl: string | null;
  product: {
    slug: string;
    type: ProductType;
    title: string;
    eventDate: string | null;
    venue: string | null;
    city: string | null;
  };
  courseAccess: boolean;
  ticket: { code: string } | null;
};

export type CourseContent = {
  slug: string;
  title: string;
  summary: string;
  instructor: string | null;
  since: string;
  lessons: { number: number; title: string; minutes: number | null }[];
};

export const STATUS_LABEL: Record<OrderStatus, string> = {
  PENDING: "Aguardando pagamento",
  PAID: "Pago",
  EXPIRED: "Expirado",
  FAILED: "Falhou",
};

export const PROVIDER_LABEL: Record<Order["provider"], string> = {
  STRIPE: "Cartão (Stripe)",
  MERCADO_PAGO: "Pix (Mercado Pago)",
};

/** GET autenticado na API. null = sem login ou não encontrado. */
async function authedGet<T>(path: string): Promise<T | null> {
  const token = await getSessionToken();
  if (!token) return null;
  const res = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (res.status === 401 || res.status === 404) return null;
  if (!res.ok) throw new Error(`API respondeu ${res.status} em ${path}`);
  return (await res.json()) as T;
}

export async function listMyOrders(): Promise<Order[]> {
  return (await authedGet<Order[]>("/orders")) ?? [];
}

export function getOrder(id: string) {
  return authedGet<Order>(`/orders/${encodeURIComponent(id)}`);
}

export function getCourse(slug: string) {
  return authedGet<CourseContent>(`/library/courses/${encodeURIComponent(slug)}`);
}
'''

NEW["web/app/checkout/actions.ts"] = r'''"use server";

import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

export type CheckoutState = { error: string | null };

/** Pede à API um pagamento e manda a pessoa para a página do provedor. */
export async function startCheckout(_prev: CheckoutState, formData: FormData): Promise<CheckoutState> {
  const slug = String(formData.get("slug") ?? "");
  const loginUrl = `/entrar?next=/produtos/${encodeURIComponent(slug)}`;

  const token = await getSessionToken();
  if (!token) redirect(loginUrl);

  let res: Response;
  try {
    res = await fetch(`${API_URL}/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ productSlug: slug, provider: "STRIPE" }),
    });
  } catch {
    return { error: "A API não respondeu. Confira se ela está rodando." };
  }

  if (res.status === 401) redirect(loginUrl);
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { message?: string } | null;
    return { error: body?.message ?? "Não consegui iniciar o pagamento. Tente de novo." };
  }

  const { redirectUrl } = (await res.json()) as { redirectUrl: string };
  redirect(redirectUrl);
}
'''

NEW["web/app/checkout/CheckoutForm.tsx"] = r'''"use client";

import { useActionState } from "react";
import { SubmitButton } from "@/components/SubmitButton";
import { startCheckout, type CheckoutState } from "./actions";

const initial: CheckoutState = { error: null };

export function CheckoutForm({ slug }: { slug: string }) {
  const [state, action] = useActionState(startCheckout, initial);
  return (
    <form action={action}>
      <input type="hidden" name="slug" value={slug} />
      {state.error && (
        <p className="form-error form-error--box" role="alert">
          {state.error}
        </p>
      )}
      <SubmitButton pendingLabel="Abrindo o pagamento…">Comprar com cartão</SubmitButton>
    </form>
  );
}
'''

NEW["web/components/TicketQr.tsx"] = r'''import QRCode from "qrcode";

/** QR code do ingresso, gerado no servidor. Dentro dele vai só o código. */
export async function TicketQr({ code, size = 200 }: { code: string; size?: number }) {
  const src = await QRCode.toDataURL(code, { width: size, margin: 1 });
  return <img src={src} width={size} height={size} alt={`QR code do ingresso ${code}`} className="qr" />;
}
'''

NEW["web/components/StatusBadge.tsx"] = r'''import { STATUS_LABEL, type OrderStatus } from "@/lib/orders";

export function StatusBadge({ status }: { status: OrderStatus }) {
  return <span className={`status status--${status.toLowerCase()}`}>{STATUS_LABEL[status]}</span>;
}
'''

NEW["web/app/pedidos/[id]/CheckAgain.tsx"] = r'''"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

const AUTO_TRIES = 20; // ~1 minuto conferindo sozinho

/** Recarrega o pedido a cada 3s por um tempo, e oferece o botão "Já paguei". */
export function CheckAgain() {
  const router = useRouter();
  const [checking, startCheck] = useTransition();
  const [tries, setTries] = useState(0);

  useEffect(() => {
    if (tries >= AUTO_TRIES) return;
    const timer = setTimeout(() => {
      startCheck(() => router.refresh());
      setTries((n) => n + 1);
    }, 3000);
    return () => clearTimeout(timer);
  }, [tries, router]);

  return (
    <button
      type="button"
      className="button"
      disabled={checking}
      onClick={() => startCheck(() => router.refresh())}
    >
      {checking ? "Verificando…" : "Já paguei, verificar agora"}
    </button>
  );
}
'''

NEW["web/app/pedidos/[id]/page.tsx"] = r'''import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { getOrder, PROVIDER_LABEL, type Order } from "@/lib/orders";
import { formatDate, formatPrice } from "@/lib/format";
import { StatusBadge } from "@/components/StatusBadge";
import { TicketQr } from "@/components/TicketQr";
import { CheckAgain } from "./CheckAgain";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Pedido · Checkout Cursos" };

function Delivery({ order }: { order: Order }) {
  if (order.ticket) {
    return (
      <div className="delivery delivery--ticket">
        <TicketQr code={order.ticket.code} />
        <div>
          <h2>Seu ingresso está pronto</h2>
          <p className="ticket-code">{order.ticket.code}</p>
          {order.product.eventDate && <p>{formatDate(order.product.eventDate)}</p>}
          {order.product.venue && (
            <p className="muted">
              {order.product.venue}
              {order.product.city ? ` · ${order.product.city}` : ""}
            </p>
          )}
          <p className="muted">Mostre o QR code na entrada. Ele também fica em Minhas compras.</p>
        </div>
      </div>
    );
  }
  if (order.courseAccess) {
    return (
      <div className="delivery">
        <h2>Acesso liberado</h2>
        <p className="muted">O curso já está na sua conta.</p>
        <Link href={`/meus-cursos/${order.product.slug}`} className="button button--inline">
          Começar o curso
        </Link>
      </div>
    );
  }
  return null;
}

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const user = await getCurrentUser();
  if (!user) redirect(`/entrar?next=/pedidos/${encodeURIComponent(id)}`);

  const order = await getOrder(id);
  if (!order) notFound();

  return (
    <section className="order">
      <div className="order-card">
        <div className="order-card__head">
          <StatusBadge status={order.status} />
          <span className="muted">Pedido {order.id.slice(-8).toUpperCase()}</span>
        </div>
        <h1>{order.product.title}</h1>
        <p className="order-card__amount">
          {formatPrice(order.amountCents, order.currency)} · {PROVIDER_LABEL[order.provider]}
        </p>

        {order.status === "PAID" && (
          <>
            <p className="order-card__lead">Pagamento confirmado. Tudo certo com a sua compra!</p>
            <Delivery order={order} />
          </>
        )}

        {order.status === "PENDING" && (
          <>
            <p className="order-card__lead">
              Estamos confirmando seu pagamento com o provedor. Isso costuma levar poucos segundos.
            </p>
            <div className="order-card__actions">
              <CheckAgain />
              {order.checkoutUrl && (
                <a href={order.checkoutUrl} className="link-button">
                  Ainda não paguei, voltar para o pagamento
                </a>
              )}
            </div>
          </>
        )}

        {order.status === "EXPIRED" && (
          <>
            <p className="order-card__lead">
              O tempo para pagar acabou e nada foi cobrado. Você pode começar de novo quando quiser.
            </p>
            <Link href={`/produtos/${order.product.slug}`} className="button button--inline">
              Tentar de novo
            </Link>
          </>
        )}

        {order.status === "FAILED" && (
          <>
            <p className="order-card__lead">Não conseguimos criar esse pagamento. Nada foi cobrado.</p>
            <Link href={`/produtos/${order.product.slug}`} className="button button--inline">
              Tentar de novo
            </Link>
          </>
        )}
      </div>
      <Link href="/minhas-compras" className="back">
        Ver todas as compras →
      </Link>
    </section>
  );
}
'''

NEW["web/app/minhas-compras/page.tsx"] = r'''import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { listMyOrders, PROVIDER_LABEL } from "@/lib/orders";
import { formatDate, formatPrice } from "@/lib/format";
import { StatusBadge } from "@/components/StatusBadge";
import { TicketQr } from "@/components/TicketQr";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Minhas compras · Checkout Cursos" };

export default async function MyPurchasesPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/entrar?next=/minhas-compras");

  const orders = await listMyOrders();
  const courses = orders.filter((o) => o.status === "PAID" && o.courseAccess);
  const tickets = orders.filter((o) => o.status === "PAID" && o.ticket);

  return (
    <section className="account">
      <h1>Minhas compras</h1>
      <p className="account__email">Conectado como {user.email}</p>

      {orders.length === 0 && (
        <div className="notice">
          <h2>Você ainda não tem compras</h2>
          <p>
            Seus cursos e ingressos aparecem aqui depois do pagamento. <Link href="/">Ver a vitrine</Link>
          </p>
        </div>
      )}

      {courses.length > 0 && (
        <>
          <h2 className="section-title">Cursos</h2>
          <div className="owned-grid">
            {courses.map((o) => (
              <Link key={o.id} href={`/meus-cursos/${o.product.slug}`} className="owned owned--course">
                <span className="badge badge--course">Curso</span>
                <strong>{o.product.title}</strong>
                <span className="owned__cta">Acessar curso →</span>
              </Link>
            ))}
          </div>
        </>
      )}

      {tickets.length > 0 && (
        <>
          <h2 className="section-title">Ingressos</h2>
          <div className="owned-grid">
            {tickets.map((o) => (
              <div key={o.id} className="owned owned--ticket">
                <TicketQr code={o.ticket!.code} size={132} />
                <div>
                  <span className="badge badge--ticket">Ingresso</span>
                  <strong>{o.product.title}</strong>
                  {o.product.eventDate && <span className="muted">{formatDate(o.product.eventDate)}</span>}
                  <span className="ticket-code ticket-code--small">{o.ticket!.code}</span>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {orders.length > 0 && (
        <>
          <h2 className="section-title">Pedidos</h2>
          <ul className="order-list">
            {orders.map((o) => (
              <li key={o.id}>
                <Link href={`/pedidos/${o.id}`} className="order-row">
                  <span className="order-row__title">
                    <strong>{o.product.title}</strong>
                    <span className="muted">
                      {formatDate(o.createdAt)} · {PROVIDER_LABEL[o.provider]}
                    </span>
                  </span>
                  <span className="order-row__end">
                    <span>{formatPrice(o.amountCents, o.currency)}</span>
                    <StatusBadge status={o.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
'''

NEW["web/app/meus-cursos/[slug]/page.tsx"] = r'''import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { getCourse } from "@/lib/orders";
import { formatDate } from "@/lib/format";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Meu curso · Checkout Cursos" };

export default async function MyCoursePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const user = await getCurrentUser();
  if (!user) redirect(`/entrar?next=/meus-cursos/${encodeURIComponent(slug)}`);

  const course = await getCourse(slug);
  if (!course) {
    return (
      <section className="account">
        <div className="notice">
          <h2>Você ainda não tem acesso a esse curso</h2>
          <p>
            O acesso é liberado assim que o pagamento é confirmado.{" "}
            <Link href={`/produtos/${slug}`}>Ver o curso</Link>
          </p>
        </div>
      </section>
    );
  }

  return (
    <section className="course-area">
      <Link href="/minhas-compras" className="back">
        ← Minhas compras
      </Link>
      <span className="badge badge--course">Seu curso</span>
      <h1>{course.title}</h1>
      <p className="product__summary">{course.summary}</p>
      <p className="muted">
        {course.instructor ? `${course.instructor} · ` : ""}acesso desde {formatDate(course.since)}
      </p>

      <ol className="lessons">
        {course.lessons.map((l) => (
          <li key={l.number} className="lesson">
            <span className="lesson__number">{l.number}</span>
            <span className="lesson__title">{l.title}</span>
            {l.minutes && <span className="muted">{l.minutes} min</span>}
          </li>
        ))}
      </ol>
      <p className="muted lessons__note">As aulas são de exemplo: o foco deste projeto é a compra e a liberação do acesso.</p>
    </section>
  );
}
'''

NEW["web/app/produtos/[slug]/page.tsx"] = r'''import Link from "next/link";
import { notFound } from "next/navigation";
import { ApiUnavailableError, getProduct, type Product } from "@/lib/api";
import { formatDate, formatDuration, formatPrice } from "@/lib/format";
import { TypeBadge } from "@/components/ProductCard";
import { ApiOffline } from "@/components/ApiOffline";
import { getCurrentUser } from "@/lib/auth";
import { listMyOrders } from "@/lib/orders";
import { CheckoutForm } from "@/app/checkout/CheckoutForm";

export const dynamic = "force-dynamic";

function Details({ product }: { product: Product }) {
  const rows: [string, string][] = [];
  if (product.course) {
    const c = product.course;
    if (c.lessonsCount) rows.push(["Aulas", String(c.lessonsCount)]);
    if (c.durationMinutes) rows.push(["Duração", formatDuration(c.durationMinutes)]);
    if (c.instructor) rows.push(["Instrutor", c.instructor]);
    rows.push(["Acesso", "Liberado logo após a confirmação do pagamento"]);
  }
  if (product.ticket) {
    const t = product.ticket;
    if (t.eventDate) rows.push(["Quando", formatDate(t.eventDate)]);
    if (t.venue) rows.push(["Onde", t.venue]);
    if (t.city) rows.push(["Cidade", t.city]);
    if (t.capacity) rows.push(["Lotação", `${t.capacity} pessoas`]);
    rows.push(["Entrada", "Ingresso com QR code após a confirmação do pagamento"]);
  }
  return (
    <dl className="details">
      {rows.map(([k, v]) => (
        <div key={k} className="details__row">
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export default async function ProductPage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ cancelado?: string }>;
}) {
  const { slug } = await params;
  const { cancelado } = await searchParams;

  let product: Product | null;
  try {
    product = await getProduct(slug);
  } catch (err) {
    if (err instanceof ApiUnavailableError) return <ApiOffline />;
    throw err;
  }
  if (!product) notFound();

  const user = await getCurrentUser();
  const orders = user ? await listMyOrders().catch(() => []) : [];
  const ownsCourse = orders.some((o) => o.product.slug === slug && o.courseAccess);
  const ticketsHere = orders.filter((o) => o.product.slug === slug && o.ticket).length;

  return (
    <article className="product">
      <Link href="/" className="back">
        ← Voltar para a vitrine
      </Link>

      <div className="product__layout">
        <div>
          <TypeBadge type={product.type} />
          <h1 className="product__title">{product.title}</h1>
          <p className="product__summary">{product.summary}</p>
          <p className="product__description">{product.description}</p>
          <Details product={product} />
        </div>

        <aside className="buy-box">
          <p className="buy-box__price">{formatPrice(product.priceCents, product.currency)}</p>
          {cancelado && !ownsCourse && (
            <p className="hint buy-box__hint">Pagamento cancelado. Nada foi cobrado.</p>
          )}
          {!user ? (
            <>
              <Link href={`/entrar?next=/produtos/${product.slug}`} className="button">
                Entrar para comprar
              </Link>
              <p className="buy-box__note">Você só precisa entrar na hora da compra.</p>
            </>
          ) : ownsCourse ? (
            <>
              <Link href={`/meus-cursos/${product.slug}`} className="button">
                Acessar curso
              </Link>
              <p className="buy-box__note">Você já tem esse curso.</p>
            </>
          ) : (
            <>
              <CheckoutForm slug={product.slug} />
              <p className="buy-box__note">
                {ticketsHere > 0 && (
                  <>
                    Você já tem {ticketsHere} {ticketsHere === 1 ? "ingresso" : "ingressos"} deste evento.{" "}
                  </>
                )}
                Modo de teste: use o cartão 4242 4242 4242 4242.
              </p>
            </>
          )}
        </aside>
      </div>
    </article>
  );
}
'''

CSS_ADDITION = r'''
/* ---------------------------------------------------------------- Pagamentos (etapa 3) */
.muted {
  color: var(--muted);
}

.button--inline {
  display: inline-block;
  width: auto;
  text-decoration: none;
  text-align: center;
}

a.button {
  display: block;
  text-align: center;
  text-decoration: none;
}

a.button.button--inline {
  display: inline-block;
}

.buy-box__hint {
  margin: 0 0 12px;
}

.status {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
  white-space: nowrap;
}

.status--pending {
  background: #fff4d6;
  color: #8a5a00;
}

.status--paid {
  background: #dff5e6;
  color: #17663a;
}

.status--expired,
.status--failed {
  background: #efede6;
  color: var(--muted);
}

/* Página do pedido */
.order {
  max-width: 620px;
  margin: 48px auto 0;
}

.order-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 32px;
  margin-bottom: 20px;
}

.order-card__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  font-size: 0.9rem;
}

.order-card h1 {
  margin: 16px 0 4px;
  font-size: 1.6rem;
  letter-spacing: -0.02em;
}

.order-card__amount {
  margin: 0;
  color: var(--muted);
}

.order-card__lead {
  margin: 20px 0;
}

.order-card__actions {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}

.order-card__actions a.link-button {
  text-decoration: none;
  font-size: 0.95rem;
}

.delivery {
  border-top: 1px solid var(--border);
  padding-top: 20px;
}

.delivery h2 {
  margin: 0 0 6px;
  font-size: 1.15rem;
}

.delivery p {
  margin: 0 0 6px;
}

.delivery .button {
  margin-top: 12px;
}

.delivery--ticket {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 24px;
  align-items: center;
}

.qr {
  display: block;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: #fff;
}

.ticket-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-weight: 700;
  font-size: 1.05rem;
  letter-spacing: 0.04em;
}

.ticket-code--small {
  font-size: 0.85rem;
}

/* Minhas compras */
.section-title {
  font-size: 1.15rem;
  margin: 36px 0 14px;
}

.owned-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.owned {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  text-decoration: none;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.owned .badge--course,
.course-area .badge--course {
  background: var(--course);
}

.owned .badge--ticket {
  background: var(--ticket);
}

.owned--course:hover {
  border-color: var(--accent);
}

.owned__cta {
  color: var(--accent);
  font-weight: 600;
  margin-top: auto;
}

.owned--ticket {
  flex-direction: row;
  align-items: center;
  gap: 16px;
}

.owned--ticket > div {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
}

.order-list {
  list-style: none;
  margin: 0;
  padding: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.order-list li + li {
  border-top: 1px solid var(--border);
}

.order-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 14px 20px;
  text-decoration: none;
}

.order-row:hover {
  background: #faf9f6;
}

.order-row__title {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.order-row__title .muted {
  font-size: 0.85rem;
}

.order-row__end {
  display: flex;
  align-items: center;
  gap: 12px;
  white-space: nowrap;
}

/* Área do curso */
.course-area {
  padding-top: 32px;
  max-width: 760px;
}

.course-area h1 {
  font-size: clamp(1.6rem, 4vw, 2.2rem);
  letter-spacing: -0.03em;
  margin: 12px 0 4px;
}

.lessons {
  list-style: none;
  margin: 28px 0 12px;
  padding: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.lesson {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 20px;
}

.lesson + .lesson {
  border-top: 1px solid var(--border);
}

.lesson__number {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--course);
  color: var(--course-ink);
  font-size: 0.8rem;
  font-weight: 700;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.lesson__title {
  flex: 1;
}

.lessons__note {
  font-size: 0.85rem;
}

@media (max-width: 600px) {
  .order {
    margin-top: 24px;
  }

  .order-card {
    padding: 24px 20px;
  }

  .delivery--ticket {
    grid-template-columns: 1fr;
    justify-items: center;
    text-align: center;
  }

  .order-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
  }
}
'''

README_ADDITION = r'''
## Etapa 3: pagamento com cartão (Stripe)

Fluxo: **Comprar** cria um pedido na API, a API cria uma Checkout Session no
Stripe e devolve a página de pagamento. Depois de pagar, o Stripe manda a pessoa
para `/pedidos/[id]`, e essa página pergunta ao Stripe se o pagamento entrou.

- O redirect de sucesso **não** confirma nada: quem confirma é a consulta ao
  provedor (e, na etapa 5, o webhook).
- O preço vem do banco, nunca do navegador.
- `markPaid` é idempotente: muda o status e entrega o produto numa transação só,
  então rodar duas vezes não libera nada em dobro.
- O Stripe é o primeiro provedor de uma interface `PaymentGateway`; o Mercado
  Pago entra na etapa 4 sem mexer nos pedidos.

Rotas novas da API (todas pedem login): `POST /orders`, `GET /orders`,
`GET /orders/:id`, `GET /library/courses/:slug`.

Cartão de teste: `4242 4242 4242 4242`, qualquer validade futura, qualquer CVC.
'''

APP_MODULE_IMPORT_OLD = 'import { AuthModule } from "./auth/auth.module.js";'
APP_MODULE_IMPORT_NEW = 'import { AuthModule } from "./auth/auth.module.js";\nimport { OrdersModule } from "./orders/orders.module.js";'


def backup_if_changed(path: Path, new_text: str) -> None:
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if old != new_text:
            bak = path.with_name(path.name + BAK)
            if not bak.exists():
                bak.write_text(old, encoding="utf-8")
                print(f"  cópia de segurança: {bak.name}")


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    backup_if_changed(path, text)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  ok  {rel}")


def append_once(root: Path, rel: str, marker: str, text: str) -> None:
    path = root / rel
    if not path.exists():
        print(f"  !!  {rel} não encontrado, pulei")
        return
    current = path.read_text(encoding="utf-8")
    if marker in current:
        print(f"  --  {rel} já estava atualizado")
        return
    path.write_text(current.rstrip("\n") + "\n" + text, encoding="utf-8", newline="\n")
    print(f"  ok  {rel}")


def patch_schema(root: Path) -> bool:
    rel = "api/prisma/schema.prisma"
    path = root / rel
    text = path.read_text(encoding="utf-8")
    if "model Order " in text:
        print(f"  --  {rel} já estava atualizado")
        return True
    # Relações de volta em User e Product (o Prisma exige os dois lados).
    user_old = "  sessions  Session[]\n}"
    user_new = (
        "  sessions  Session[]\n"
        "  orders      Order[]\n"
        "  enrollments Enrollment[]\n"
        "  tickets     Ticket[]\n}"
    )
    product_old = "  @@index([type, active])\n}"
    product_new = (
        "  orders      Order[]\n"
        "  enrollments Enrollment[]\n"
        "  tickets     Ticket[]\n\n"
        "  @@index([type, active])\n}"
    )
    if user_old not in text or product_old not in text:
        print(f"  !!  {rel}: não reconheci os models User/Product. Me mande esse arquivo.")
        return False
    backup_if_changed(path, "")
    text = text.replace(user_old, user_new, 1).replace(product_old, product_new, 1)
    text = text.rstrip("\n") + "\n" + SCHEMA_ADDITION
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  ok  {rel}")
    return True


def patch_app_module(root: Path) -> None:
    rel = "api/src/app.module.ts"
    path = root / rel
    text = path.read_text(encoding="utf-8")
    if "OrdersModule" in text:
        print(f"  --  {rel} já estava atualizado")
        return
    if APP_MODULE_IMPORT_OLD not in text or "AuthModule]" not in text:
        print(f"  !!  {rel}: não achei o AuthModule. Rodou a etapa 2? Me mande esse arquivo.")
        return
    text = text.replace(APP_MODULE_IMPORT_OLD, APP_MODULE_IMPORT_NEW, 1)
    text = text.replace("AuthModule]", "AuthModule, OrdersModule]", 1)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  ok  {rel}")


def patch_readme(root: Path) -> None:
    path = root / "README.md"
    if path.exists():
        append_once(root, "README.md", "## Etapa 3: pagamento com cartão", README_ADDITION)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(args[0] if args else ".").resolve()

    if not (root / "api" / "prisma" / "schema.prisma").exists() or not (root / "web" / "app").exists():
        print(f"Não achei as pastas api/ e web/ em {root}.")
        print("Rode este script na pasta principal do projeto, ou passe o caminho dela.")
        sys.exit(1)
    if not (root / "api" / "src" / "auth" / "auth.service.ts").exists():
        print("Não achei o login da etapa 2 (api/src/auth). Rode o setup_etapa2.py antes.")
        sys.exit(1)

    print(f"Atualizando {root}\n")
    print("API")
    if not patch_schema(root):
        sys.exit(1)
    append_once(root, "api/.env.example", "STRIPE_SECRET_KEY", API_ENV_ADDITION)
    for rel, text in NEW.items():
        if rel.startswith("api/"):
            write(root, rel, text)
    patch_app_module(root)

    print("\nWeb")
    for rel, text in NEW.items():
        if rel.startswith("web/"):
            write(root, rel, text)
    append_once(root, "web/app/globals.css", "Pagamentos (etapa 3)", CSS_ADDITION)

    print("\nREADME e .gitignore")
    patch_readme(root)
    append_once(root, ".gitignore", "*" + BAK, "*" + BAK + "\n")

    print(
        """
Pronto. Agora:

  1. Coloque no api/.env a linha (com a sua chave de teste do Stripe):
       STRIPE_SECRET_KEY=sk_test_...

  2. Pare a API (Ctrl+C) e, dentro de api/, rode:
       npm install stripe
       npx prisma migrate dev --name pagamentos
       npx prisma generate
       npm run start:dev

  3. Pare o front (Ctrl+C) e, dentro de web/, rode:
       npm install qrcode
       npm install -D @types/qrcode
       npm run dev

  4. Abra um produto, clique em "Comprar com cartão" e pague com
     4242 4242 4242 4242 (validade futura, qualquer CVC).
"""
    )


if __name__ == "__main__":
    main()
