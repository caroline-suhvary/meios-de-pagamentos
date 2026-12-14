import { createHash, randomBytes } from "node:crypto";

/** Gera um token aleatório (vai no link/cookie) e o hash dele (vai no banco). */
export function newToken() {
  const token = randomBytes(32).toString("base64url");
  return { token, hash: hashToken(token) };
}

export function hashToken(token: string) {
  return createHash("sha256").update(token).digest("hex");
}
