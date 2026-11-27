"use client";

import { useState } from "react";
import { Activity, Database, FileCode2, Globe, Lock } from "lucide-react";
import type { ChatResponse } from "@/lib/types";

interface Props {
  result: ChatResponse | null;
  livePreviewText: string;
}

export function PrivacyInspectorRail({ result, livePreviewText }: Props) {
  const [portalUrl, setPortalUrl] = useState("https://www.pmhealthprogram.gov.pk");
  const [portalStatus, setPortalStatus] = useState<string | null>(null);
  const [checkingPortal, setCheckingPortal] = useState(false);

  async function handlePortalCheck(e: React.FormEvent) {
    e.preventDefault();
    setCheckingPortal(true);
    setPortalStatus(null);
    try {
      const res = await fetch("/api/portals/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: portalUrl }),
      });
      const data = await res.json();
      if (!res.ok) {
        setPortalStatus(`BLOCKED (${res.status}): ${data.detail ?? "SSRF policy"}`);
      } else {
        setPortalStatus(
          data.reachable
            ? `VERIFIED HTTP ${data.status_code} (${data.latency_ms}ms)`
            : `ALLOWLISTED (unreachable: ${data.error ?? "network"})`
        );
      }
    } catch {
      setPortalStatus("Check failed (API offline)");
    } finally {
      setCheckingPortal(false);
    }
  }

  const inspector = result?.inspector;

  return (
    <aside
      aria-label="Privacy and Citation X-Ray Inspector"
      className="flex flex-col border-t border-[#222226] bg-[#0A0A0B] lg:border-t-0 lg:border-l"
    >
      <div className="flex items-center justify-between border-b border-[#222226] bg-[#111113] px-4 py-3">
        <div className="flex items-center gap-2">
          <Lock className="h-3.5 w-3.5 text-[#10B981]" strokeWidth={1.75} />
          <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-[#F4F4F5]">
            Privacy & Citation X-Ray
          </h2>
        </div>
        {inspector && (
          <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] tabular-nums text-[#8E8E98]">
            {inspector.total_latency_ms.toFixed(1)} ms
          </span>
        )}
      </div>

      <div className="flex-1 divide-y divide-[#222226] overflow-y-auto">
        {/* Section 1: Ephemeral PII Vault */}
        <section className="p-4">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
              <Database className="h-3.5 w-3.5" strokeWidth={1.75} />
              Ephemeral PII Vault
            </span>
            <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
              {inspector ? `${inspector.vault_backend} · TTL ${inspector.ttl_seconds}s` : "standby"}
            </span>
          </div>

          {!inspector || inspector.tokens.length === 0 ? (
            <div className="rounded border border-[#222226] bg-[#111113] px-3 py-2.5 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
              {livePreviewText
                ? "Local pre-scan active. Submit query to inspect tokenized vault state."
                : "No sensitive tokens stored. Raw PII never leaves the session boundary."}
            </div>
          ) : (
            <div className="overflow-hidden rounded border border-[#222226] bg-[#111113]">
              <table className="w-full text-left font-[family-name:var(--font-jetbrains-mono)] text-xs">
                <thead className="border-b border-[#222226] text-[10px] uppercase text-[#8E8E98]">
                  <tr>
                    <th className="px-2.5 py-1.5 font-medium">Token</th>
                    <th className="px-2.5 py-1.5 font-medium">Category</th>
                    <th className="px-2.5 py-1.5 font-medium">Masked Vault</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#222226]">
                  {inspector.tokens.map((item) => (
                    <tr key={item.token}>
                      <td className="px-2.5 py-1.5 text-[#10B981]">{item.token}</td>
                      <td className="px-2.5 py-1.5 text-[#8E8E98]">{item.category}</td>
                      <td className="px-2.5 py-1.5 text-[#F4F4F5]">{item.masked_preview}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Section 2: LangGraph Node Transitions */}
        <section className="p-4">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
              <Activity className="h-3.5 w-3.5" strokeWidth={1.75} />
              LangGraph Execution Trace
            </span>
            {inspector && (
              <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
                {inspector.llm_mode}
              </span>
            )}
          </div>

          {!inspector ? (
            <p className="font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
              intake → pii_shield → route_intent → retrieve_and_draft → verify_citations → rehydrate
            </p>
          ) : (
            <ol className="space-y-1.5">
              {inspector.node_traces.map((trace, idx) => (
                <li
                  key={trace.node}
                  className="flex items-center justify-between gap-2 rounded border border-[#222226] bg-[#111113] px-2.5 py-1.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px]"
                >
                  <div className="min-w-0 truncate">
                    <span className="mr-2 text-[#8E8E98]">0{idx + 1}</span>
                    <span className="text-[#F4F4F5]">{trace.node}</span>
                    <span className="ml-2 text-[#8E8E98]">{trace.detail}</span>
                  </div>
                  <span className="shrink-0 tabular-nums text-[#10B981]">
                    {trace.latency_ms.toFixed(2)}ms
                  </span>
                </li>
              ))}
            </ol>
          )}
        </section>

        {/* Section 3: Exact Sanitized Prompt Dispatched to LLM */}
        <section className="p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
              <FileCode2 className="h-3.5 w-3.5" strokeWidth={1.75} />
              Sanitized Prompt Sent Downstream
            </span>
            {inspector && (
              <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
                0 raw PII
              </span>
            )}
          </div>
          <pre className="max-h-52 overflow-auto rounded border border-[#222226] bg-[#111113] p-3 font-[family-name:var(--font-jetbrains-mono)] text-[11px] leading-relaxed whitespace-pre-wrap text-[#8E8E98]">
            {inspector?.llm_prompt ??
              "Run a query to inspect the exact sanitized prompt & Civic Pack context dispatched to the reasoning node."}
          </pre>
        </section>

        {/* Section 4: SSRF-Hardened Allowlisted Portal Checker */}
        <section className="p-4">
          <div className="mb-2 flex items-center justify-between">
            <label
              htmlFor="portal-check-input"
              className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]"
            >
              <Globe className="h-3.5 w-3.5" strokeWidth={1.75} />
              SSRF-Hardened Portal Probe
            </label>
          </div>
          <form onSubmit={handlePortalCheck} className="flex gap-2">
            <input
              id="portal-check-input"
              type="url"
              value={portalUrl}
              onChange={(e) => setPortalUrl(e.target.value)}
              placeholder="https://id.nadra.gov.pk"
              className="min-w-0 flex-1 rounded border border-[#222226] bg-[#111113] px-2.5 py-1.5 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#F4F4F5] placeholder:text-[#8E8E98]/60 focus:border-[#10B981] focus:outline-none"
            />
            <button
              type="submit"
              disabled={checkingPortal}
              className="shrink-0 rounded border border-[#222226] bg-[#16161A] px-2.5 py-1.5 text-xs font-medium text-[#F4F4F5] transition-colors duration-150 hover:border-[#8E8E98] disabled:opacity-50"
            >
              {checkingPortal ? "Checking" : "Verify"}
            </button>
          </form>
          {portalStatus && (
            <p
              className={`mt-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] ${
                portalStatus.startsWith("BLOCKED") ? "text-[#F59E0B]" : "text-[#10B981]"
              }`}
            >
              {portalStatus}
            </p>
          )}
        </section>
      </div>
    </aside>
  );
}
