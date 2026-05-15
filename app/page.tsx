import Image from "next/image";
import { McpInstallSections } from "@/app/components/McpInstallSections";

export default function Home() {
  return (
    <main className="landing-shell">
      <nav className="topbar" aria-label="Site header">
        <Image
          src="/dota2-official-logo.png"
          alt="Dota 2"
          width={167}
          height={33}
          className="topbar-logo"
          priority
        />
        <a href="/mcp" className="endpoint-link">
          /mcp
        </a>
      </nav>

      <section className="hero">
        <p className="eyebrow">Remote MCP server</p>
        <h1>Dota 2 data for your AI client.</h1>
        <p className="hero-copy">
          Add one HTTP endpoint and let Claude, ChatGPT, Codex, or any MCP client query Dota 2 heroes,
          abilities, items, and derived gameplay signals.
        </p>
        <McpInstallSections />
      </section>

      <section className="features" aria-label="MCP server features">
        <div>
          <p className="eyebrow">Tools</p>
          <h2>What the server exposes</h2>
        </div>
        <ul>
          <li>
            <strong>search_dota_data</strong>
            <span>Natural-language lookup across heroes, abilities, items, and semantic documents.</span>
          </li>
          <li>
            <strong>get_dota_entity</strong>
            <span>Fetch one exact hero, ability, or item by ID after search returns a candidate.</span>
          </li>
          <li>
            <strong>get_dota_stats</strong>
            <span>Patch metadata, dataset counts, and top derived capability labels.</span>
          </li>
        </ul>
      </section>

      <footer className="footer-note">
        <span>Read-only. Stateless. Vercel-ready.</span>
        <span>Logo asset from Valve&apos;s Dota site CDN.</span>
      </footer>
    </main>
  );
}
