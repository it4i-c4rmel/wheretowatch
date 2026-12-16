import { getApiHealth } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const health = await getApiHealth();

  return (
    <main className="shell">
      <p className="eyebrow">WhereToWatch</p>
      <h1>
        Where to watch <em>anything</em>.
      </h1>
      <p className="status" data-ok={health.ok}>
        <span className="dot" aria-hidden="true" />
        {health.ok ? `API online · v${health.version} · ${health.environment}` : "API unreachable"}
      </p>
    </main>
  );
}
