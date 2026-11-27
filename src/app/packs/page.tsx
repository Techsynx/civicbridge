"use client";

import { useEffect, useState } from "react";
import { Check, Copy, FolderGit2, ShieldCheck } from "lucide-react";
import type { CivicPackItem } from "@/lib/types";

export default function PacksPage() {
  const [packs, setPacks] = useState<CivicPackItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/packs")
      .then((res) => res.json())
      .then((data) => setPacks(data.packs ?? []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  function copyText(id: string, value: string) {
    void navigator.clipboard?.writeText(value);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  }

  const activePacks = packs.filter((p) => !p.is_template);
  const templatePack = packs.find((p) => p.is_template);

  return (
    <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-6">
      <div className="mb-8 border-b border-[#222226] pb-5">
        <div className="flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#10B981]">
          <FolderGit2 className="h-4 w-4" />
          <span>OPEN-SOURCE CIVIC PACK REGISTRY</span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-[#F4F4F5]">
          Verified Civic Packs & Contributor Schema
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-[#8E8E98]">
          Each Civic Pack is a deterministic YAML manifest plus Markdown guide sections. Every
          citation tag `[doc_id:section]` is indexed locally and allowlisted for SSRF-safe portal checks.
        </p>
      </div>

      {loading ? (
        <div className="rounded border border-[#222226] bg-[#111113] p-6 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
          Loading Civic Packs from /api/packs...
        </div>
      ) : (
        <div className="space-y-8">
          {activePacks.map((pack) => (
            <section
              key={pack.pack_id}
              className="rounded border border-[#222226] bg-[#111113]"
            >
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#222226] p-5">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-lg font-semibold text-[#F4F4F5]">{pack.name}</h2>
                    <span className="rounded border border-[#10B981]/30 bg-[#10B981]/10 px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
                      v{pack.version}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#8E8E98]">
                    {pack.jurisdiction} · Languages: {pack.languages.join(", ")} · {pack.sections.length} indexed sections
                  </p>
                  <p className="mt-2 max-w-3xl text-sm text-[#F4F4F5]/90">{pack.description}</p>
                </div>

                <div className="rounded border border-[#222226] bg-[#0A0A0B] px-3 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px]">
                  <div className="mb-1 text-[#8E8E98]">VERIFIED HELPLINES</div>
                  {Object.entries(pack.helplines).map(([k, v]) => (
                    <div key={k} className="text-[#F4F4F5]">
                      <span className="text-[#10B981]">{k}:</span> {v}
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 divide-y divide-[#222226] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
                <div className="p-5">
                  <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#8E8E98]">
                    Indexed Citation Sections ({pack.sections.length})
                  </h3>
                  <div className="space-y-2">
                    {pack.sections.map((sec) => (
                      <details
                        key={sec.citation_id}
                        className="civic-accordion rounded border border-[#222226] bg-[#0A0A0B] px-3 py-2"
                      >
                        <summary className="text-xs font-medium text-[#F4F4F5]">
                          <span className="font-[family-name:var(--font-jetbrains-mono)] text-[#10B981]">
                            [{sec.citation_id}]
                          </span>
                          <span>{sec.title}</span>
                        </summary>
                        <p className="mt-2 border-t border-[#222226] pt-2 text-xs leading-relaxed text-[#8E8E98]">
                          {sec.content}
                        </p>
                      </details>
                    ))}
                  </div>
                </div>

                <div className="p-5">
                  <h3 className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#8E8E98]">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
                    SSRF-Allowlisted Official Portals ({pack.allowed_portals.length})
                  </h3>
                  <ul className="space-y-2">
                    {pack.allowed_portals.map((portal) => (
                      <li
                        key={portal.domain}
                        className="flex items-center justify-between rounded border border-[#222226] bg-[#0A0A0B] px-3 py-2 text-xs"
                      >
                        <span className="text-[#F4F4F5]">{portal.label}</span>
                        <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
                          {portal.domain}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          ))}

          {templatePack && (
            <section className="rounded border border-[#222226] bg-[#111113] p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#F4F4F5]">
                    Contributor Starter Pack (`civic_packs/_template_pack/`)
                  </h2>
                  <p className="text-xs text-[#8E8E98]">
                    Copy this manifest and Markdown structure to add support for another city, province, or country.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => copyText("manifest", templatePack.raw_manifest_yaml)}
                  className="inline-flex items-center gap-1.5 rounded border border-[#222226] bg-[#0A0A0B] px-3 py-1.5 text-xs font-medium text-[#F4F4F5] transition-colors duration-150 hover:border-[#10B981]"
                >
                  {copiedId === "manifest" ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-[#10B981]" />
                      <span>Copied manifest.yaml</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      <span>Copy manifest.yaml</span>
                    </>
                  )}
                </button>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <pre className="overflow-auto rounded border border-[#222226] bg-[#0A0A0B] p-4 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                  {templatePack.raw_manifest_yaml}
                </pre>
                <pre className="overflow-auto rounded border border-[#222226] bg-[#0A0A0B] p-4 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                  {templatePack.raw_sample_md}
                </pre>
              </div>
            </section>
          )}
        </div>
      )}
    </main>
  );
}
