import { API_URL, type ProductType } from "@/lib/api";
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
