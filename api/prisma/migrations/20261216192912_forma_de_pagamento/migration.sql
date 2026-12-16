-- CreateEnum
CREATE TYPE "PaymentMethod" AS ENUM ('CARD', 'PIX');

-- AlterTable
ALTER TABLE "Order" ADD COLUMN     "method" "PaymentMethod" NOT NULL DEFAULT 'CARD';
