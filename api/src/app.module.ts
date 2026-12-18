import { Module } from "@nestjs/common";
import { ConfigModule } from "@nestjs/config";
import { PrismaModule } from "./prisma/prisma.module.js";
import { ProductsModule } from "./products/products.module.js";
import { AuthModule } from "./auth/auth.module.js";
import { OrdersModule } from "./orders/orders.module.js";
import { WebhooksModule } from "./webhooks/webhooks.module.js";
import { HealthController } from "./health.controller.js";

@Module({
  imports: [ConfigModule.forRoot({ isGlobal: true }), PrismaModule, ProductsModule, AuthModule, OrdersModule, WebhooksModule],
  controllers: [HealthController],
})
export class AppModule {}
