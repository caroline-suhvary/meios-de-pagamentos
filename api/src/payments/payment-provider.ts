import type { PaymentProvider as ProviderId } from "../generated/prisma/client.js";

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
