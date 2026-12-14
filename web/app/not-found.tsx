import Link from "next/link";

export default function NotFound() {
  return (
    <div className="notice">
      <h2>Não encontramos essa página</h2>
      <p>
        <Link href="/">Voltar para a vitrine</Link>
      </p>
    </div>
  );
}
