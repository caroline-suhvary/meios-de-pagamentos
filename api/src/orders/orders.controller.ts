import { Body, Controller, Get, Param, Post, UseGuards } from "@nestjs/common";
import type { AuthUser } from "../auth/auth.service.js";
import { CurrentUser, SessionGuard } from "../auth/session.guard.js";
import { OrdersService } from "./orders.service.js";

@Controller()
@UseGuards(SessionGuard)
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  /** Começa uma compra e devolve a página de pagamento do provedor. */
  @Post("orders")
  create(@CurrentUser() user: AuthUser, @Body() body: { productSlug?: unknown; provider?: unknown }) {
    return this.orders.create(user, body?.productSlug, body?.provider);
  }

  @Get("orders")
  list(@CurrentUser() user: AuthUser) {
    return this.orders.listMine(user);
  }

  /** O botão "Já paguei" chama isto: consulta o provedor e devolve o pedido atualizado. */
  @Get("orders/:id")
  find(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.orders.findMine(user, id);
  }

  @Get("library/courses/:slug")
  course(@CurrentUser() user: AuthUser, @Param("slug") slug: string) {
    return this.orders.course(user, slug);
  }
}
