import type { Metadata } from "next";
import Link from "next/link";
import { getCurrentUser } from "@/lib/auth";
import { logout } from "./entrar/actions";
import "./globals.css";

export const metadata: Metadata = {
  title: "Checkout Cursos",
  description: "Cursos e ingressos para eventos de tecnologia.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();

  return (
    <html lang="pt-BR">
      <body suppressHydrationWarning>
        <header className="site-header">
          <div className="container site-header__inner">
            <Link href="/" className="logo">
              Checkout<span>Cursos</span>
            </Link>
            <nav className="site-nav">
              <Link href="/?tipo=cursos" className="site-nav__catalog">
                Cursos
              </Link>
              <Link href="/?tipo=ingressos" className="site-nav__catalog">
                Ingressos
              </Link>
              {user ? (
                <>
                  <Link href="/minhas-compras">Minhas compras</Link>
                  <form action={logout}>
                    <button type="submit" className="nav-button" title={user.email}>
                      Sair
                    </button>
                  </form>
                </>
              ) : (
                <Link href="/entrar" className="nav-cta">
                  Entrar
                </Link>
              )}
            </nav>
          </div>
        </header>
        <main className="container">{children}</main>
        <footer className="site-footer">
          <div className="container">Projeto de estudo · pagamentos com Stripe e Mercado Pago</div>
        </footer>
      </body>
    </html>
  );
}
