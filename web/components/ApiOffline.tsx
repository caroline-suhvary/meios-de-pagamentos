export function ApiOffline() {
  return (
    <div className="notice">
      <h2>A API não respondeu</h2>
      <p>
        Confira se a API está rodando (<code>npm run start:dev</code> dentro de <code>api/</code>) e se o{" "}
        <code>API_URL</code> do <code>web/.env.local</code> aponta para a porta certa.
      </p>
    </div>
  );
}
