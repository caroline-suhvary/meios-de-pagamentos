import Link from "next/link";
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
