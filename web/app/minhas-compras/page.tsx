import type { Metadata } from "next";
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
