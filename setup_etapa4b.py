#!/usr/bin/env python3
"""
Etapa 4b - Pix pelo Stripe

Rode na pasta principal do projeto (a que tem as pastas api/ e web/),
depois do setup_etapa4.py:
  python setup_etapa4b.py
ou indique o caminho:
  python setup_etapa4b.py C:/caminho/do/projeto

O que faz:
  - api/: o pedido ganha a forma de pagamento (CARD ou PIX). Cartão vai para
          o Stripe; o Pix vai para o provedor de PIX_PROVIDER no api/.env:
          STRIPE (padrão) ou MERCADO_PAGO. O código do Mercado Pago continua
          no projeto, pronto para ser ligado depois.
  - web/: "Pagar com Pix" abre o Pix na página do Stripe; a página do pedido
          confirma sozinha quando o Pix é pago.

Não mexe em .env, .env.local nem package.json, e não precisa de pacote novo.
Antes de trocar um arquivo, guarda uma cópia com final .bak-etapa4.
"""
import sys
from pathlib import Path

BAK = ".bak-etapa4"
NEW = {}

NEW['api/src/payments/payment-provider.ts'] = r'''import type {
  PaymentMethod,
  PaymentProvider as ProviderId,
} from "../generated/prisma/client.js";

export type { PaymentMethod, ProviderId };

export type CheckoutInput = {
  orderId: string;
  title: string;
  amountCents: number;
  currency: string;
  email: string;
  /** Cartão ou Pix. */
  method: PaymentMethod;
  /** Para onde o provedor manda a pessoa depois de pagar. */
  returnUrl: string;
  /** Para onde vai quem desistir no meio. */
  cancelUrl: string;
};

export type CheckoutResult = {
  /** Id do pagamento no provedor, guardado no pedido. */
  providerRef: string;
  /** Para onde mandar a pessoa: a página do provedor ou a nossa (Pix do Mercado Pago). */
  redirectUrl: string;
  /** Só no Pix mostrado na nossa página: o código "copia e cola" e quando ele vence. */
  pix?: { code: string; expiresAt: Date };
};

/** O que o pedido espera receber. Serve para conferir o valor pago. */
export type ExpectedAmount = { amountCents: number; currency: string };

export type ProviderStatus = "pending" | "paid" | "expired";

/**
 * O que todo provedor precisa saber fazer. O resto da API só conversa com
 * esta interface, então trocar ou somar provedores não mexe nos pedidos.
 */
export interface PaymentGateway {
  readonly id: ProviderId;
  /** Formas de pagamento que este provedor atende. */
  readonly methods: readonly PaymentMethod[];
  createCheckout(input: CheckoutInput): Promise<CheckoutResult>;
  /**
   * Pergunta ao provedor como está o pagamento. É a fonte da verdade.
   * Só responde "paid" se o valor pago for o valor do pedido.
   */
  fetchStatus(providerRef: string, expected: ExpectedAmount): Promise<ProviderStatus>;
}
'''

NEW['api/src/payments/stripe.gateway.ts'] = r'''import { BadGatewayException, Injectable, Logger, ServiceUnavailableException } from "@nestjs/common";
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
'''

NEW['api/src/payments/payments.service.ts'] = r'''import { BadRequestException, Injectable, Logger } from "@nestjs/common";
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
'''

NEW['api/src/orders/orders.service.ts'] = r'''import { ConflictException, Injectable, Logger, NotFoundException } from "@nestjs/common";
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
'''

NEW['api/src/orders/orders.controller.ts'] = r'''import { Body, Controller, Get, Param, Post, UseGuards } from "@nestjs/common";
import type { AuthUser } from "../auth/auth.service.js";
import { CurrentUser, SessionGuard } from "../auth/session.guard.js";
import { OrdersService } from "./orders.service.js";

@Controller()
@UseGuards(SessionGuard)
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  /** Começa uma compra. method: "CARD" ou "PIX". A API escolhe o provedor. */
  @Post("orders")
  create(@CurrentUser() user: AuthUser, @Body() body: { productSlug?: unknown; method?: unknown }) {
    return this.orders.create(user, body?.productSlug, body?.method);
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

NEW['web/lib/orders.ts'] = r'''import { API_URL, type ProductType } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

export type OrderStatus = "PENDING" | "PAID" | "EXPIRED" | "FAILED";

export type Order = {
  id: string;
  status: OrderStatus;
  provider: "STRIPE" | "MERCADO_PAGO";
  method: "CARD" | "PIX";
  amountCents: number;
  currency: string;
  createdAt: string;
  paidAt: string | null;
  checkoutUrl: string | null;
  pix: { code: string; expiresAt: string } | null;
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

const PROVIDER_NAME: Record<Order["provider"], string> = {
  STRIPE: "Stripe",
  MERCADO_PAGO: "Mercado Pago",
};

/** Ex.: "Pix (Stripe)", "Cartão (Stripe)". */
export function paymentLabel(order: Pick<Order, "provider" | "method">) {
  const method = order.method === "PIX" ? "Pix" : "Cartão";
  return `${method} (${PROVIDER_NAME[order.provider]})`;
}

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

NEW['web/app/checkout/actions.ts'] = r'''"use server";

import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";
import { getSessionToken } from "@/lib/auth";

export type CheckoutState = { error: string | null };

const METHODS = ["CARD", "PIX"] as const;

/**
 * Pede à API um pagamento e manda a pessoa para onde a API indicar:
 * a página do Stripe (cartão ou Pix) ou a nossa página do pedido
 * (Pix do Mercado Pago, se PIX_PROVIDER=MERCADO_PAGO na API).
 */
export async function startCheckout(_prev: CheckoutState, formData: FormData): Promise<CheckoutState> {
  const slug = String(formData.get("slug") ?? "");
  const method = String(formData.get("method") ?? "");
  if (!METHODS.includes(method as (typeof METHODS)[number])) {
    return { error: "Escolha uma forma de pagamento." };
  }
  const loginUrl = `/entrar?next=/produtos/${encodeURIComponent(slug)}`;

  const token = await getSessionToken();
  if (!token) redirect(loginUrl);

  let res: Response;
  try {
    res = await fetch(`${API_URL}/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ productSlug: slug, method }),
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

NEW['web/app/checkout/CheckoutForm.tsx'] = r'''"use client";

import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { startCheckout, type CheckoutState } from "./actions";

const initial: CheckoutState = { error: null };

type Method = "CARD" | "PIX";

/** Botão que sabe se foi ele o clicado (o formulário tem dois). */
function PayButton({ method, label, secondary }: { method: Method; label: string; secondary?: boolean }) {
  const { pending, data } = useFormStatus();
  const mine = pending && data?.get("method") === method;
  return (
    <button
      type="submit"
      name="method"
      value={method}
      disabled={pending}
      className={secondary ? "button button--secondary" : "button"}
    >
      {mine ? (method === "PIX" ? "Gerando o Pix…" : "Abrindo o pagamento…") : label}
    </button>
  );
}

export function CheckoutForm({ slug }: { slug: string }) {
  const [state, action] = useActionState(startCheckout, initial);
  return (
    <form action={action} className="pay-form">
      <input type="hidden" name="slug" value={slug} />
      {state.error && (
        <p className="form-error form-error--box" role="alert">
          {state.error}
        </p>
      )}
      <PayButton method="PIX" label="Pagar com Pix" />
      <PayButton method="CARD" label="Pagar com cartão" secondary />
    </form>
  );
}
'''

NEW['web/app/pedidos/[id]/page.tsx'] = r'''import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { getOrder, paymentLabel, type Order } from "@/lib/orders";
import { formatDate, formatPrice } from "@/lib/format";
import { StatusBadge } from "@/components/StatusBadge";
import { TicketQr } from "@/components/TicketQr";
import { PixPayment } from "@/components/PixPayment";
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
          {formatPrice(order.amountCents, order.currency)} · {paymentLabel(order)}
        </p>

        {order.status === "PAID" && (
          <>
            <p className="order-card__lead">Pagamento confirmado. Tudo certo com a sua compra!</p>
            <Delivery order={order} />
          </>
        )}

        {order.status === "PENDING" && order.pix && (
          <>
            <p className="order-card__lead">Pague com Pix para liberar sua compra.</p>
            <PixPayment code={order.pix.code} expiresAt={order.pix.expiresAt} />
            <div className="order-card__actions">
              {/* 200 x 3s = 10 minutos conferindo sozinho */}
              <CheckAgain autoTries={200} />
            </div>
          </>
        )}

        {order.status === "PENDING" && !order.pix && (
          <>
            <p className="order-card__lead">
              {order.method === "PIX"
                ? "Assim que o Pix for pago, esta página confirma sozinha."
                : "Estamos confirmando seu pagamento com o provedor. Isso costuma levar poucos segundos."}
            </p>
            <div className="order-card__actions">
              {/* Pix: a pessoa ainda vai abrir o banco, então confere por 10 minutos */}
              <CheckAgain autoTries={order.method === "PIX" ? 200 : 20} />
              {order.checkoutUrl && (
                <a href={order.checkoutUrl} className="link-button">
                  {order.method === "PIX" ? "Ainda não paguei, voltar para o Pix" : "Ainda não paguei, voltar para o pagamento"}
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

NEW['web/app/produtos/[slug]/page.tsx'] = r'''import Link from "next/link";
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
                Modo de teste: no cartão, use 4242 4242 4242 4242. No Pix, use o CPF 000.000.000-00.
              </p>
            </>
          )}
        </aside>
      </div>
    </article>
  );
}
'''


ENUM_OLD = "enum PaymentProvider {\n  STRIPE\n  MERCADO_PAGO\n}\n"
ENUM_NEW = ENUM_OLD + "\nenum PaymentMethod {\n  CARD\n  PIX\n}\n"
FIELD_OLD = "  provider     PaymentProvider\n"
FIELD_NEW = FIELD_OLD + "  /// Cartão ou Pix. O provedor de cada um é escolhido na API.\n  method       PaymentMethod   @default(CARD)\n"

MP_OLD = '  readonly id = "MERCADO_PAGO" as const;\n'
MP_NEW = MP_OLD + '  readonly methods = ["PIX"] as const;\n'

COMPRAS = "web/app/minhas-compras/page.tsx"
COMPRAS_PATCHES = [
    ('import { listMyOrders, PROVIDER_LABEL } from "@/lib/orders";',
     'import { listMyOrders, paymentLabel } from "@/lib/orders";'),
    ("{PROVIDER_LABEL[o.provider]}", "{paymentLabel(o)}"),
]

API_ENV_ADDITION = """
# Quem faz o Pix (etapa 4b): STRIPE (padrão) ou MERCADO_PAGO
# No Stripe, ative o Pix em Configurações > Métodos de pagamento (modo de teste).
PIX_PROVIDER=STRIPE
"""

README_ADDITION = """
## Etapa 4b: Pix pelo Stripe

O Pix passou a sair pelo Stripe, na mesma conta do cartão. O pedido guarda a
forma de pagamento (`CARD` ou `PIX`) e a API escolhe o provedor:

- Cartão: sempre Stripe.
- Pix: `PIX_PROVIDER` no `api/.env`, `STRIPE` (padrão) ou `MERCADO_PAGO`.
  O provedor do Mercado Pago (etapa 4) continua no código, pronto para ligar.

No Stripe, o Pix abre na página de pagamento dele (Checkout), com
`allowed_payment_method_types: ["pix"]` e validade de 30 minutos
(`payment_method_options.pix.expires_after_seconds`). O Pix é assíncrono: a
sessão fica `complete` com `payment_status: "unpaid"` até o Pix ser pago, e a
página do pedido continua consultando o Stripe.

Teste: CPF `000.000.000-00`, depois o botão de simular a leitura do QR code,
que abre uma página de teste do Stripe para aprovar ou deixar vencer o Pix.
"""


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


def patch(root: Path, rel: str, pairs: list[tuple[str, str]], done_marker: str) -> bool:
    """Troca trechos exatos de um arquivo. Para se não achar algum."""
    path = root / rel
    if not path.exists():
        print(f"  !!  {rel} não encontrado. Rodou o setup_etapa4.py antes?")
        return False
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if done_marker in text:
        print(f"  --  {rel} já estava atualizado")
        return True
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  !!  {rel}: não achei o trecho que eu precisava trocar. Me mande esse arquivo.")
            return False
        text = text.replace(old, new, 1)
    backup_if_changed(path, "")
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  ok  {rel}")
    return True


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(args[0] if args else ".").resolve()

    if not (root / "api" / "prisma" / "schema.prisma").exists() or not (root / "web" / "app").exists():
        print(f"Não achei as pastas api/ e web/ em {root}.")
        print("Rode este script na pasta principal do projeto, ou passe o caminho dela.")
        sys.exit(1)
    if not (root / "api" / "src" / "payments" / "mercadopago.gateway.ts").exists():
        print("Não achei a etapa 4 (api/src/payments/mercadopago.gateway.ts). Rode o setup_etapa4.py antes.")
        sys.exit(1)

    print(f"Atualizando {root}\n")
    ok = True
    print("API")
    ok &= patch(root, "api/prisma/schema.prisma", [(ENUM_OLD, ENUM_NEW), (FIELD_OLD, FIELD_NEW)], "enum PaymentMethod")
    ok &= patch(root, "api/src/payments/mercadopago.gateway.ts", [(MP_OLD, MP_NEW)], "readonly methods")
    if not ok:
        sys.exit(1)
    append_once(root, "api/.env.example", "PIX_PROVIDER", API_ENV_ADDITION)
    for rel, text in NEW.items():
        if rel.startswith("api/"):
            write(root, rel, text)

    print("\nWeb")
    if not patch(root, COMPRAS, COMPRAS_PATCHES, "paymentLabel"):
        sys.exit(1)
    for rel, text in NEW.items():
        if rel.startswith("web/"):
            write(root, rel, text)

    print("\nREADME e .gitignore")
    if (root / "README.md").exists():
        append_once(root, "README.md", "## Etapa 4b", README_ADDITION)
    append_once(root, ".gitignore", "*" + BAK, "*" + BAK + "\n")

    print(
        """
Pronto. Agora:

  1. No painel do Stripe, em modo de teste: Configurações > Métodos de
     pagamento > Pix > ativar.

  2. No api/.env, acrescente a linha:
       PIX_PROVIDER=STRIPE
     (sem ela, o padrão já é STRIPE). Pode apagar MP_ACCESS_TOKEN e
     MP_TEST_APPROVE se quiser; eles não atrapalham.

  3. Pare a API (Ctrl+C) e, dentro de api/, rode:
       npx prisma migrate dev --name forma_de_pagamento
       npx prisma generate
       npm run start:dev

  4. O front pode continuar rodando. Abra um produto e clique em
     "Pagar com Pix". Na página do Stripe, use o CPF 000.000.000-00 e
     o botão de simular a leitura do QR code.
"""
    )


if __name__ == "__main__":
    main()
