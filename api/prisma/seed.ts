import "dotenv/config";
import { PrismaPg } from "@prisma/adapter-pg";
import { PrismaClient, ProductType } from "../src/generated/prisma/client.js";

const prisma = new PrismaClient({
  adapter: new PrismaPg({ connectionString: process.env["DATABASE_URL"]! }),
});

const products = [
  {
    slug: "typescript-do-zero",
    type: ProductType.COURSE,
    title: "TypeScript do zero",
    summary: "Tipos, generics e boas práticas para sair do JavaScript com segurança.",
    description:
      "Um curso prático que começa nos tipos básicos e chega em generics, utilitários e narrowing. Cada módulo termina com um exercício aplicado.",
    priceCents: 14900,
    lessonsCount: 32,
    durationMinutes: 420,
    instructor: "Equipe Checkout Cursos",
  },
  {
    slug: "apis-com-nestjs",
    type: ProductType.COURSE,
    title: "APIs com NestJS",
    summary: "Módulos, injeção de dependência e testes em uma API de verdade.",
    description:
      "Construa uma API completa com NestJS: módulos, providers, validação, banco com Prisma e testes. Ideal depois do básico de TypeScript.",
    priceCents: 19900,
    lessonsCount: 40,
    durationMinutes: 600,
    instructor: "Equipe Checkout Cursos",
  },
  {
    slug: "pagamentos-na-pratica",
    type: ProductType.COURSE,
    title: "Pagamentos na prática",
    summary: "Webhooks, idempotência e Pix explicados sem mistério.",
    description:
      "Entenda como um pagamento online funciona de ponta a ponta: checkout, confirmação por webhook, idempotência, estornos e Pix.",
    priceCents: 9900,
    lessonsCount: 18,
    durationMinutes: 240,
    instructor: "Equipe Checkout Cursos",
  },
  {
    slug: "meetup-node-sp",
    type: ProductType.TICKET,
    title: "Meetup Node.js SP",
    summary: "Uma noite de palestras curtas sobre Node, TypeScript e arquitetura.",
    description:
      "Três palestras de 20 minutos, networking e coffee break. Traga seu notebook para a sessão de perguntas no final.",
    priceCents: 3000,
    eventDate: new Date("2027-03-18T19:00:00-03:00"),
    venue: "Auditório Paulista",
    city: "São Paulo, SP",
    capacity: 120,
  },
  {
    slug: "workshop-pix-rio",
    type: ProductType.TICKET,
    title: "Workshop: integrando Pix",
    summary: "Meio período de prática integrando Pix em uma loja de exemplo.",
    description:
      "Workshop hands-on: você sai com uma integração Pix funcionando em ambiente de teste. Vagas limitadas.",
    priceCents: 12000,
    eventDate: new Date("2027-04-10T09:00:00-03:00"),
    venue: "Hub Centro",
    city: "Rio de Janeiro, RJ",
    capacity: 40,
  },
  {
    slug: "conf-front-bh",
    type: ProductType.TICKET,
    title: "Conferência Front-end BH",
    summary: "Um dia inteiro sobre React, Next.js e CSS moderno.",
    description:
      "Palestras, painéis e lightning talks sobre o ecossistema front-end. Inclui almoço e acesso às gravações.",
    priceCents: 18000,
    eventDate: new Date("2027-05-22T08:30:00-03:00"),
    venue: "Centro de Convenções",
    city: "Belo Horizonte, MG",
    capacity: 500,
  },
];

async function main() {
  for (const p of products) {
    await prisma.product.upsert({
      where: { slug: p.slug },
      update: p,
      create: p,
    });
  }
  console.log(`Seed concluído: ${products.length} produtos.`);
}

main()
  .catch((err) => {
    console.error(err);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
