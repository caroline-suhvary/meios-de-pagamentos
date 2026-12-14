import { Injectable, NotFoundException } from "@nestjs/common";
import { PrismaService } from "../prisma/prisma.service.js";
import type { Product, ProductType } from "../generated/prisma/client.js";

export type ProductDto = {
  id: string;
  slug: string;
  type: ProductType;
  title: string;
  summary: string;
  description: string;
  priceCents: number;
  currency: string;
  course: { lessonsCount: number | null; durationMinutes: number | null; instructor: string | null } | null;
  ticket: { eventDate: string | null; venue: string | null; city: string | null; capacity: number | null } | null;
};

function toDto(p: Product): ProductDto {
  return {
    id: p.id,
    slug: p.slug,
    type: p.type,
    title: p.title,
    summary: p.summary,
    description: p.description,
    priceCents: p.priceCents,
    currency: p.currency,
    course:
      p.type === "COURSE"
        ? { lessonsCount: p.lessonsCount, durationMinutes: p.durationMinutes, instructor: p.instructor }
        : null,
    ticket:
      p.type === "TICKET"
        ? { eventDate: p.eventDate?.toISOString() ?? null, venue: p.venue, city: p.city, capacity: p.capacity }
        : null,
  };
}

@Injectable()
export class ProductsService {
  constructor(private readonly prisma: PrismaService) {}

  async list(type?: ProductType): Promise<ProductDto[]> {
    const rows = await this.prisma.product.findMany({
      where: { active: true, ...(type ? { type } : {}) },
      orderBy: [{ type: "asc" }, { createdAt: "asc" }],
    });
    return rows.map(toDto);
  }

  async findBySlug(slug: string): Promise<ProductDto> {
    const row = await this.prisma.product.findFirst({ where: { slug, active: true } });
    if (!row) throw new NotFoundException("Produto não encontrado");
    return toDto(row);
  }
}
