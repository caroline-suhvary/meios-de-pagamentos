export type ProductType = "COURSE" | "TICKET";

export type Product = {
  id: string;
  slug: string;
  type: ProductType;
  title: string;
  summary: string;
  description: string;
  priceCents: number;
  currency: string;
  course: { lessonsCount: number | null; durationMinutes: number | null; instructor: string | null } | null;
  ticket: { eventDate: string | null; venue: string | null; city: string | null; capacity: number | null } | null;
};

export const API_URL = process.env.API_URL ?? "http://localhost:3001";

export class ApiUnavailableError extends Error {}

async function get<T>(path: string): Promise<T | null> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  } catch {
    throw new ApiUnavailableError(`Não consegui falar com a API em ${API_URL}`);
  }
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API respondeu ${res.status} em ${path}`);
  return (await res.json()) as T;
}

export async function listProducts(type?: ProductType): Promise<Product[]> {
  const query = type ? `?type=${type}` : "";
  return (await get<Product[]>(`/products${query}`)) ?? [];
}

export function getProduct(slug: string): Promise<Product | null> {
  return get<Product>(`/products/${encodeURIComponent(slug)}`);
}
