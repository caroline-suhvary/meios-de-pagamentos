import type {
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
