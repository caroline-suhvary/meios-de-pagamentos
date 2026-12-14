import Link from "next/link";
import type { Product } from "@/lib/api";
import { formatDate, formatDuration, formatPrice } from "@/lib/format";

export function ProductMeta({ product }: { product: Product }) {
  if (product.course) {
    const { lessonsCount, durationMinutes } = product.course;
    return (
      <p className="meta">
        {lessonsCount ? `${lessonsCount} aulas` : null}
        {lessonsCount && durationMinutes ? " · " : null}
        {durationMinutes ? formatDuration(durationMinutes) : null}
      </p>
    );
  }
  if (product.ticket) {
    const { eventDate, city } = product.ticket;
    return (
      <p className="meta">
        {eventDate ? formatDate(eventDate) : null}
        {eventDate && city ? " · " : null}
        {city}
      </p>
    );
  }
  return null;
}

export function TypeBadge({ type }: { type: Product["type"] }) {
  return (
    <span className={`badge badge--${type.toLowerCase()}`}>
      {type === "COURSE" ? "Curso" : "Ingresso"}
    </span>
  );
}

export function ProductCard({ product }: { product: Product }) {
  return (
    <Link href={`/produtos/${product.slug}`} className="card">
      <div className={`card__cover card__cover--${product.type.toLowerCase()}`}>
        <TypeBadge type={product.type} />
      </div>
      <div className="card__body">
        <h2 className="card__title">{product.title}</h2>
        <p className="card__summary">{product.summary}</p>
        <ProductMeta product={product} />
        <p className="card__price">{formatPrice(product.priceCents, product.currency)}</p>
      </div>
    </Link>
  );
}
