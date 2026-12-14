import { BadRequestException, Controller, Get, Param, Query } from "@nestjs/common";
import { ProductsService } from "./products.service.js";
import { ProductType } from "../generated/prisma/client.js";

const TYPES = Object.values(ProductType) as string[];

@Controller("products")
export class ProductsController {
  constructor(private readonly products: ProductsService) {}

  @Get()
  list(@Query("type") type?: string) {
    if (type && !TYPES.includes(type)) {
      throw new BadRequestException(`type deve ser um de: ${TYPES.join(", ")}`);
    }
    return this.products.list(type as ProductType | undefined);
  }

  @Get(":slug")
  findOne(@Param("slug") slug: string) {
    return this.products.findBySlug(slug);
  }
}
