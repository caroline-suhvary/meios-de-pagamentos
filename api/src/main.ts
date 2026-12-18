import "reflect-metadata";
import { NestFactory } from "@nestjs/core";
import { AppModule } from "./app.module.js";

async function bootstrap() {
  // rawBody: o webhook do Stripe precisa do corpo exatamente como chegou
  // para conferir a assinatura.
  const app = await NestFactory.create(AppModule, { rawBody: true });
  app.enableCors({ origin: process.env.WEB_URL ?? "http://localhost:3000" });
  app.enableShutdownHooks();
  const port = Number(process.env.PORT ?? 3001);
  await app.listen(port);
  console.log(`API rodando em http://localhost:${port}`);
}
await bootstrap();
