import QRCode from "qrcode";
import { CopyButton } from "@/components/CopyButton";

const time = new Intl.DateTimeFormat("pt-BR", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Sao_Paulo",
});

/** QR code e "copia e cola" de um Pix pendente. */
export async function PixPayment({ code, expiresAt }: { code: string; expiresAt: string }) {
  const src = await QRCode.toDataURL(code, { width: 220, margin: 1 });
  return (
    <div className="pix">
      <img src={src} width={220} height={220} alt="QR code do Pix" className="qr" />
      <div className="pix__body">
        <ol className="pix__steps">
          <li>Abra o app do seu banco e escolha pagar com Pix.</li>
          <li>Aponte a câmera para o QR code ou use o código abaixo.</li>
          <li>Esta página confirma sozinha quando o pagamento cair.</li>
        </ol>
        <label className="pix__label" htmlFor="pix-code">
          Pix copia e cola
        </label>
        <textarea id="pix-code" className="pix__code" readOnly rows={3} value={code} />
        <CopyButton text={code} />
        <p className="muted pix__expires">Válido até as {time.format(new Date(expiresAt))}.</p>
      </div>
    </div>
  );
}
