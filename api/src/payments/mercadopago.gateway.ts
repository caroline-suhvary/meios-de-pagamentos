import { BadGatewayException, Injectable, Logger, ServiceUnavailableException } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import type {
  CheckoutInput,
  CheckoutResult,
  ExpectedAmount,
  PaymentGateway,
  ProviderStatus,
} from "./payment-provider.js";

/** Quanto tempo a pessoa tem para pagar o Pix. */
const PIX_MINUTES = 30;

/** O pedaço da resposta da Orders API do Mercado Pago que a gente usa. */
type MpOrder = {
  id: string;
  status: string;
  status_detail?: string;
  total_amount?: string;
  external_reference?: string;
  transactions?: {
    payments?: {
      id: string;
      status?: string;
      amount?: string;
      date_of_expiration?: string;
      payment_method?: { id?: string; qr_code?: string; ticket_url?: string };
    }[];
  };
};

type MpError = { message?: string; errors?: { code?: string; message?: string; details?: string[] }[] };

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Pix pelo Mercado Pago, usando a Orders API (Checkout Transparente).
 * Diferente do Stripe, não tem página de pagamento: a API devolve o código
 * "copia e cola" e a nossa própria página do pedido mostra o QR code.
 */
@Injectable()
export class MercadoPagoGateway implements PaymentGateway {
  readonly id = "MERCADO_PAGO" as const;
  readonly methods = ["PIX"] as const;
  private readonly logger = new Logger("MercadoPago");
  private readonly token: string | null;
  private readonly testApprove: boolean;
  private readonly baseUrl: string;

  constructor(config: ConfigService) {
    this.token = config.get<string>("MP_ACCESS_TOKEN")?.trim() || null;
    this.testApprove = config.get<string>("MP_TEST_APPROVE")?.trim() === "true";
    // Só muda em testes automatizados; no dia a dia fica o endereço oficial.
    this.baseUrl = (config.get<string>("MP_API_URL") || "https://api.mercadopago.com").replace(/\/$/, "");
    if (this.token && this.testApprove) {
      this.logger.warn("MP_TEST_APPROVE=true: os Pix de teste vão ser aprovados sozinhos. Nunca use isso com credencial de produção.");
    }
  }

  async createCheckout(input: CheckoutInput): Promise<CheckoutResult> {
    if (input.currency !== "BRL") {
      throw new BadGatewayException("O Pix só aceita valores em reais (BRL).");
    }
    const amount = (input.amountCents / 100).toFixed(2); // a API quer texto: "149.00"

    let order = await this.call<MpOrder>(
      "POST",
      "/v1/orders",
      {
        type: "online",
        processing_mode: "automatic",
        // Liga o pedido do Mercado Pago ao nosso.
        external_reference: input.orderId,
        total_amount: amount,
        payer: {
          email: input.email,
          // No ambiente de teste, o nome "APRO" faz o Mercado Pago aprovar o
          // Pix sozinho, alguns segundos depois. É o jeito oficial de testar.
          ...(this.testApprove ? { first_name: "APRO" } : {}),
        },
        transactions: {
          payments: [
            {
              amount,
              payment_method: { id: "pix", type: "bank_transfer" },
              // Duração (ISO 8601), contada pelo relógio do Mercado Pago.
              expiration_time: `PT${PIX_MINUTES}M`,
            },
          ],
        },
      },
      // Se a mesma chamada for repetida, o Mercado Pago devolve o mesmo pedido.
      `pix-${input.orderId}`,
    );

    // Às vezes o pedido nasce "processando", ainda sem o código. Pergunta de novo.
    for (let i = 0; i < 3 && !this.pixOf(order)?.payment_method?.qr_code; i++) {
      await sleep(1000);
      order = await this.call<MpOrder>("GET", `/v1/orders/${encodeURIComponent(order.id)}`);
    }

    const payment = this.pixOf(order);
    const code = payment?.payment_method?.qr_code;
    if (!code) {
      this.logger.error(`Pedido ${order.id} sem código Pix (status ${order.status}/${order.status_detail ?? "-"})`);
      throw new BadGatewayException("O Mercado Pago não devolveu o código Pix. Tente de novo em instantes.");
    }

    const expiresAt = payment.date_of_expiration
      ? new Date(payment.date_of_expiration)
      : new Date(Date.now() + PIX_MINUTES * 60 * 1000);

    return {
      providerRef: order.id,
      // Não existe página externa: a pessoa paga na nossa página do pedido.
      redirectUrl: input.returnUrl,
      pix: { code, expiresAt },
    };
  }

  async fetchStatus(providerRef: string, expected: ExpectedAmount): Promise<ProviderStatus> {
    const order = await this.call<MpOrder>("GET", `/v1/orders/${encodeURIComponent(providerRef)}`);
    switch (order.status) {
      case "processed": {
        // Pago. Antes de entregar, confere se o valor bate com o do pedido.
        const paidCents = Math.round(Number(order.total_amount) * 100);
        if (expected.currency !== "BRL" || paidCents !== expected.amountCents) {
          this.logger.error(
            `Pedido ${providerRef}: valor pago (${order.total_amount}) diferente do esperado (${expected.amountCents} centavos). Não vou liberar.`,
          );
          return "pending";
        }
        return "paid";
      }
      case "expired":
      case "canceled":
      case "failed":
        return "expired";
      default:
        // created, processing, action_required (esperando o Pix)...
        return "pending";
    }
  }

  private pixOf(order: MpOrder) {
    return order.transactions?.payments?.[0];
  }

  private async call<T>(method: "GET" | "POST", path: string, body?: unknown, idempotencyKey?: string): Promise<T> {
    if (!this.token) {
      throw new ServiceUnavailableException(
        "Pix ainda não configurado: coloque MP_ACCESS_TOKEN no api/.env e reinicie a API.",
      );
    }

    let res: Response;
    try {
      res = await fetch(`${this.baseUrl}${path}`, {
        method,
        headers: {
          Authorization: `Bearer ${this.token}`,
          "Content-Type": "application/json",
          ...(idempotencyKey ? { "X-Idempotency-Key": idempotencyKey } : {}),
        },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(15_000),
      });
    } catch (err) {
      this.logger.error(`${method} ${path}: ${err instanceof Error ? err.message : err}`);
      throw new BadGatewayException("Não consegui falar com o Mercado Pago. Confira a internet e tente de novo.");
    }

    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      // resposta sem JSON; usamos o texto na mensagem de erro
    }

    if (!res.ok) {
      const err = (data ?? {}) as MpError;
      const detail =
        err.errors?.map((e) => [e.message ?? e.code, ...(e.details ?? [])].filter(Boolean).join(": ")).join("; ") ||
        err.message ||
        text.slice(0, 200) ||
        `HTTP ${res.status}`;
      this.logger.error(`${method} ${path} -> ${res.status}: ${detail}`);
      if (res.status === 401) {
        throw new BadGatewayException(
          "O Mercado Pago não aceitou a credencial. Confira o MP_ACCESS_TOKEN no api/.env.",
        );
      }
      throw new BadGatewayException(`O Mercado Pago recusou o pedido: ${detail}`);
    }
    return data as T;
  }
}
