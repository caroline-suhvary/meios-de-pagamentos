import QRCode from "qrcode";

/** QR code do ingresso, gerado no servidor. Dentro dele vai só o código. */
export async function TicketQr({ code, size = 200 }: { code: string; size?: number }) {
  const src = await QRCode.toDataURL(code, { width: size, margin: 1 });
  return <img src={src} width={size} height={size} alt={`QR code do ingresso ${code}`} className="qr" />;
}
