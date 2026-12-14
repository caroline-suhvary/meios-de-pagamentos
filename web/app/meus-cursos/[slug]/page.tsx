import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { getCourse } from "@/lib/orders";
import { formatDate } from "@/lib/format";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Meu curso · Checkout Cursos" };

export default async function MyCoursePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const user = await getCurrentUser();
  if (!user) redirect(`/entrar?next=/meus-cursos/${encodeURIComponent(slug)}`);

  const course = await getCourse(slug);
  if (!course) {
    return (
      <section className="account">
        <div className="notice">
          <h2>Você ainda não tem acesso a esse curso</h2>
          <p>
            O acesso é liberado assim que o pagamento é confirmado.{" "}
            <Link href={`/produtos/${slug}`}>Ver o curso</Link>
          </p>
        </div>
      </section>
    );
  }

  return (
    <section className="course-area">
      <Link href="/minhas-compras" className="back">
        ← Minhas compras
      </Link>
      <span className="badge badge--course">Seu curso</span>
      <h1>{course.title}</h1>
      <p className="product__summary">{course.summary}</p>
      <p className="muted">
        {course.instructor ? `${course.instructor} · ` : ""}acesso desde {formatDate(course.since)}
      </p>

      <ol className="lessons">
        {course.lessons.map((l) => (
          <li key={l.number} className="lesson">
            <span className="lesson__number">{l.number}</span>
            <span className="lesson__title">{l.title}</span>
            {l.minutes && <span className="muted">{l.minutes} min</span>}
          </li>
        ))}
      </ol>
      <p className="muted lessons__note">As aulas são de exemplo: o foco deste projeto é a compra e a liberação do acesso.</p>
    </section>
  );
}
