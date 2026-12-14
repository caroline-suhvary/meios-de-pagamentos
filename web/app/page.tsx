import Link from "next/link";
import { ApiUnavailableError, listProducts, type Product, type ProductType } from "@/lib/api";
import { ProductCard } from "@/components/ProductCard";
import { ApiOffline } from "@/components/ApiOffline";

export const dynamic = "force-dynamic";

const FILTERS: { key: string; label: string; type?: ProductType }[] = [
  { key: "todos", label: "Todos" },
  { key: "cursos", label: "Cursos", type: "COURSE" },
  { key: "ingressos", label: "Ingressos", type: "TICKET" },
];

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<{ tipo?: string }>;
}) {
  const { tipo } = await searchParams;
  const active = FILTERS.find((f) => f.key === tipo) ?? FILTERS[0];

  let products: Product[] = [];
  let offline = false;
  try {
    products = await listProducts(active.type);
  } catch (err) {
    if (err instanceof ApiUnavailableError) offline = true;
    else throw err;
  }

  return (
    <>
      <section className="hero">
        <h1>Aprenda online. Encontre a comunidade ao vivo.</h1>
        <p>Cursos para estudar no seu ritmo e ingressos para eventos de tecnologia.</p>
      </section>

      <nav className="filters" aria-label="Filtrar por tipo">
        {FILTERS.map((f) => (
          <Link
            key={f.key}
            href={f.key === "todos" ? "/" : `/?tipo=${f.key}`}
            className={`filter ${f.key === active.key ? "filter--active" : ""}`}
            aria-current={f.key === active.key ? "page" : undefined}
          >
            {f.label}
          </Link>
        ))}
      </nav>

      {offline ? (
        <ApiOffline />
      ) : products.length === 0 ? (
        <div className="notice">
          <h2>Nada por aqui ainda</h2>
          <p>
            Rode <code>npx prisma db seed</code> dentro de <code>api/</code> para criar os produtos de
            exemplo.
          </p>
        </div>
      ) : (
        <section className="grid">
          {products.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </section>
      )}
    </>
  );
}
