import { Body, Controller, Get, HttpCode, Post, Req, UseGuards } from "@nestjs/common";
import type { Request } from "express";
import { AuthService, type AuthUser } from "./auth.service.js";
import { CurrentUser, SessionGuard, bearerToken } from "./session.guard.js";

@Controller("auth")
export class AuthController {
  constructor(private readonly auth: AuthService) {}

  /** Pede um link de acesso. Responde igual tendo ou não conta com esse e-mail. */
  @Post("magic-link")
  @HttpCode(202)
  requestLink(@Body() body: { email?: unknown; redirectTo?: unknown }) {
    return this.auth.requestLink(body?.email, body?.redirectTo);
  }

  /** Troca o token do link por uma sessão. */
  @Post("verify")
  @HttpCode(200)
  verify(@Body() body: { token?: unknown }) {
    return this.auth.verify(body?.token);
  }

  @Get("me")
  @UseGuards(SessionGuard)
  me(@CurrentUser() user: AuthUser) {
    return user;
  }

  @Post("logout")
  @HttpCode(204)
  async logout(@Req() req: Request) {
    const token = bearerToken(req);
    if (token) await this.auth.logout(token);
  }
}
