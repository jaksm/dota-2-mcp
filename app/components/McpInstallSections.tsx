"use client";

import { useEffect, useMemo, useState } from "react";
import { InstallCopyButton } from "@/app/components/InstallCopyButton";

const fallbackMcpUrl = "https://your-vercel-domain.vercel.app/mcp";

export function McpInstallSections() {
  const [mcpUrl, setMcpUrl] = useState(fallbackMcpUrl);

  useEffect(() => {
    setMcpUrl(`${window.location.origin}/mcp`);
  }, []);

  const configs = useMemo(() => {
    const claudeCode = `{
  "mcpServers": {
    "dota2-data": {
      "type": "http",
      "url": "${mcpUrl}"
    }
  }
}`;

    const generic = `Endpoint: ${mcpUrl}
Transport: Streamable HTTP
Protocol: 2025-06-18`;

    const chatGpt = `Name: Dota 2 Data
MCP server URL: ${mcpUrl}
Authentication: none`;

    return { claudeCode, generic, chatGpt };
  }, [mcpUrl]);

  return (
    <>
      <div className="endpoint-box">
        <code>{mcpUrl}</code>
        <InstallCopyButton text={mcpUrl} />
      </div>

      <section className="install-grid" aria-label="Install instructions">
        <article className="install-card primary">
          <div>
            <p className="eyebrow">Claude Code</p>
            <h2>Add HTTP MCP</h2>
          </div>
          <pre>{configs.claudeCode}</pre>
          <InstallCopyButton text={configs.claudeCode} />
        </article>

        <article className="install-card">
          <div>
            <p className="eyebrow">Claude Desktop</p>
            <h2>Remote connector</h2>
          </div>
          <p>
            Add a remote MCP server in Claude Desktop settings and paste the endpoint URL. Use Streamable
            HTTP transport if your client asks.
          </p>
          <pre>{configs.generic}</pre>
          <InstallCopyButton text={configs.generic} />
        </article>

        <article className="install-card">
          <div>
            <p className="eyebrow">ChatGPT / custom clients</p>
            <h2>Use the MCP URL</h2>
          </div>
          <p>
            Create a custom MCP connector, point it at the hosted URL, and leave auth disabled unless you
            protect the deployment yourself.
          </p>
          <pre>{configs.chatGpt}</pre>
          <InstallCopyButton text={configs.chatGpt} />
        </article>
      </section>
    </>
  );
}
