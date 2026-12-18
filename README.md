# Checkout Cursos

Loja de cursos e ingressos para estudar integração com pagamentos
(Stripe para cartão e Mercado Pago para Pix) usando um gateway multi-provedor.

## Etapas

1. **Base**: API NestJS + Postgres + Prisma, catálogo e vitrine
2. Login por link mágico (link no terminal ou Resend)
3. Stripe: compra com cartão de teste e entrega do curso/ingresso
4. Mercado Pago: Pix pela mesma interface de pagamento
4b. Pix pelo Stripe (o Mercado Pago fica guardado)
5. Webhook do Stripe e publicação na Vercel

## Stack

| Parte | Tecnologia |
|---|---|
| API | NestJS 12, TypeScript (ES modules) |
| Banco | Postgres (Neon) + Prisma ORM 7 |
| Front | Next.js 16, TypeScript, CSS puro |

> O Prisma está fixado na **v7** de propósito: o guia oficial do NestJS usa a v7,
> e a v8 (que o `npm install prisma` puxa por padrão) muda os comandos.

## Como rodar

Pré-requisitos: Node 22+ (recomendado 24) e Docker.

```bash
# 1. Banco
docker compose up -d

# 2. API (http://localhost:3001)
cd api
cp .env.example .env
npm install
npx prisma migrate dev --name init
npx prisma generate
npx prisma db seed
npm run start:dev

# 3. Front (http://localhost:3000), em outro terminal
cd web
cp .env.example .env.local
npm install
npm run dev
```

No Windows (PowerShell), troque `cp` por `copy`.

## Endpoints

| Método | Rota | O que faz |
|---|---|---|
| GET | `/health` | Verifica se a API e o banco respondem |
| GET | `/products` | Lista produtos ativos. Filtro opcional `?type=COURSE` ou `?type=TICKET` |
| GET | `/products/:slug` | Detalhe de um produto |

## Ver o banco

```bash
cd api
npx prisma studio
```

## Etapa 2: login por link mágico

O catálogo é aberto. O login só é pedido na hora de comprar:

1. A pessoa informa o e-mail em `/entrar`.
2. A API cria um token aleatório, guarda só o **hash** dele (`LoginToken`) e manda o link.
   O link vale 15 minutos e funciona uma vez.
3. O link abre `/entrar/verificar`, e o clique em **Entrar** troca o token por uma sessão
   (`Session`, também guardada como hash). O botão existe porque alguns programas de e-mail
   abrem links sozinhos para checar segurança, o que gastaria o link.
4. A sessão fica num cookie `httpOnly` do Next. O navegador nunca lê o token; quem fala com a
   API é o servidor do Next.

### Rodar

```bash
cd api
npx prisma migrate dev --name auth
npx prisma generate
npm run start:dev
```

### Onde o link aparece

- Sem `RESEND_API_KEY` no `api/.env`: o link aparece no terminal da API.
- Com `RESEND_API_KEY`: chega por e-mail. Sem domínio próprio verificado no Resend, ele só
  entrega no e-mail da sua conta do Resend.

### Endpoints novos

| Método | Rota | O que faz |
|---|---|---|
| POST | `/auth/magic-link` | `{ email, redirectTo }` → manda o link |
| POST | `/auth/verify` | `{ token }` → cria a sessão |
| GET | `/auth/me` | Quem está logado (`Authorization: Bearer <sessão>`) |
| POST | `/auth/logout` | Encerra a sessão |

## Etapa 3: pagamento com cartão (Stripe)

Fluxo: **Comprar** cria um pedido na API, a API cria uma Checkout Session no
Stripe e devolve a página de pagamento. Depois de pagar, o Stripe manda a pessoa
para `/pedidos/[id]`, e essa página pergunta ao Stripe se o pagamento entrou.

- O redirect de sucesso **não** confirma nada: quem confirma é a consulta ao
  provedor (e, na etapa 5, o webhook).
- O preço vem do banco, nunca do navegador.
- `markPaid` é idempotente: muda o status e entrega o produto numa transação só,
  então rodar duas vezes não libera nada em dobro.
- O Stripe é o primeiro provedor de uma interface `PaymentGateway`; o Mercado
  Pago entra na etapa 4 sem mexer nos pedidos.

Rotas novas da API (todas pedem login): `POST /orders`, `GET /orders`,
`GET /orders/:id`, `GET /library/courses/:slug`.

Cartão de teste: `4242 4242 4242 4242`, qualquer validade futura, qualquer CVC.

## Etapa 4: Pix (Mercado Pago)

Fluxo: **Pagar com Pix** cria o pedido na API, e a API cria uma *order* na
Orders API do Mercado Pago. A resposta traz o código "copia e cola"; a página
`/pedidos/[id]` mostra o QR code e consulta o Mercado Pago a cada 3 segundos.

- Segundo provedor da interface `PaymentGateway`: os pedidos não mudaram.
- Sem SDK: `fetch` direto na API REST, com `X-Idempotency-Key: pix-<pedido>`.
- O Pix vence em 30 minutos (`expiration_time: PT30M`), pelo relógio do
  Mercado Pago, não do nosso servidor.
- Antes de liberar, a API confere se o valor pago é o valor do pedido (no
  Stripe também).
- Em teste, `MP_TEST_APPROVE=true` manda `payer.first_name = "APRO"`, e o
  Mercado Pago aprova o Pix sozinho. Um Pix de teste não pode ser pago pelo app
  do banco.

## Etapa 4b: Pix pelo Stripe

O Pix passou a sair pelo Stripe, na mesma conta do cartão. O pedido guarda a
forma de pagamento (`CARD` ou `PIX`) e a API escolhe o provedor:

- Cartão: sempre Stripe.
- Pix: `PIX_PROVIDER` no `api/.env`, `STRIPE` (padrão) ou `MERCADO_PAGO`.
  O provedor do Mercado Pago (etapa 4) continua no código, pronto para ligar.

No Stripe, o Pix abre na página de pagamento dele (Checkout), com
`allowed_payment_method_types: ["pix"]` e validade de 30 minutos
(`payment_method_options.pix.expires_after_seconds`). O Pix é assíncrono: a
sessão fica `complete` com `payment_status: "unpaid"` até o Pix ser pago, e a
página do pedido continua consultando o Stripe.

Teste: CPF `000.000.000-00`, depois o botão de simular a leitura do QR code,
que abre uma página de teste do Stripe para aprovar ou deixar vencer o Pix.

## Etapa 5: webhook do Stripe

Até a etapa 4b, quem perguntava "já pagou?" era o nosso site. Com o webhook,
o Stripe avisa a API sozinho: um `POST /webhooks/stripe` a cada evento.

- **Assinatura**: o aviso chega com o cabeçalho `Stripe-Signature`. A API
  confere com o segredo `STRIPE_WEBHOOK_SECRET` (`whsec_...`) usando o corpo
  exatamente como chegou (`rawBody: true` no `main.ts`). Aviso sem assinatura
  válida recebe 400.
- **Eventos tratados**: `checkout.session.completed` (cartão já vem pago, Pix
  ainda não), `checkout.session.async_payment_succeeded` (Pix pago),
  `checkout.session.async_payment_failed` (Pix venceu) e
  `checkout.session.expired`. O resto recebe 200 e é ignorado.
- **Avisos repetidos**: o Stripe reenvia até receber 200. O id de cada evento
  fica na tabela `WebhookEvent` (chave primária), e um evento repetido é
  ignorado. Se o processamento falhar, o registro é apagado e a API responde
  erro, para o Stripe tentar de novo.
- **Sem confiar no aviso**: a API não usa o valor que vem no aviso. Ela
  pergunta de novo ao Stripe e confere o valor, na mesma rotina do botão
  "Já paguei" (`OrdersService.sync`). A consulta continua como plano B.

### Testar no computador (opcional)

Instale o [Stripe CLI](https://github.com/stripe/stripe-cli/releases), faça
`stripe login` e deixe aberto:

```bash
stripe listen --forward-to localhost:3002/webhooks/stripe --events checkout.session.completed,checkout.session.async_payment_succeeded,checkout.session.async_payment_failed,checkout.session.expired
```

Ele mostra um `whsec_...`: coloque em `STRIPE_WEBHOOK_SECRET` no `api/.env` e
reinicie a API.

## Publicação (Vercel + Neon)

Dois projetos na Vercel, do mesmo repositório:

| Projeto | Root Directory | Preset |
|---|---|---|
| API | `api` | NestJS (detectado sozinho) |
| Site | `web` | Next.js |

- A API vira uma função da Vercel. O `postinstall` roda `prisma generate`,
  porque o Prisma Client (`src/generated`) não vai para o Git.
- As migrations rodam do computador (`npx prisma migrate deploy`), no mesmo
  banco do Neon.
- Na Vercel, use a URL **com pooling** do Neon (o host tem `-pooler`). No
  computador, para as migrations, a URL direta.

Variáveis da API: `DATABASE_URL`, `WEB_URL`, `STRIPE_SECRET_KEY`,
`STRIPE_WEBHOOK_SECRET`, `PIX_PROVIDER` e, se usar, `RESEND_API_KEY` e
`EMAIL_FROM`. Variável do site: `API_URL`.

Webhook online: no painel do Stripe (modo de teste), crie um destino de
webhook para `https://<api>.vercel.app/webhooks/stripe` com os quatro
eventos acima. O `whsec_` desse destino é diferente do Stripe CLI.
