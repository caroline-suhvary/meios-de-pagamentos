import type { Metadata } from "next";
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
