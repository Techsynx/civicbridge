"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";

interface BenchmarkData {
  available: boolean;
  suite?: string;
  generated_at?: string;
  total_cases?: number;
  overall_pass_rate?: number;
  metrics?: {
    pii_zero_leak_rate: number;
    pii_passed: number;
    pii_total: number;
    citation_grounding_rate: number;
    citation_passed: number;
    citation_total: number;
    safe_abstention_rate: number;
    abstention_passed: number;
    abstention_total: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
  };
  cases?: {
    pii_protection: { id: string; sanitized_preview: string; redacted_count: number; passed: boolean }[];
    citation_grounding: { id: string; query: string; expected_doc: string; cited: string[]; top_score: number; passed: boolean }[];
    safe_abstention: { id: string; query: string; abstained: boolean; reason: string; passed: boolean }[];
  };
}

export default function BenchmarksPage() {
  const [data, setData] = useState<BenchmarkData | null>(null);

  useEffect(() => {
    fetch("/api/benchmarks")
      .then((res) => res.json())
      .then((payload: BenchmarkData) => setData(payload))
      .catch(() => setData({ available: false }));
  }, []);

  return (
    <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-6">
      <div className="mb-8 border-b border-[#222226] pb-5">
        <div className="flex items-center gap-2 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#10B981]">
          <ShieldCheck className="h-4 w-4" />
          <span>AUTOMATED SAFETY & GROUNDING SCORECARD</span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-[#F4F4F5]">
          CivicBench Evaluation Results
        </h1>
        <p className="mt-1 text-sm text-[#8E8E98]">
          Deterministic verification across adversarial PII redaction, multilingual Civic Pack
          citation grounding, and out-of-scope safe abstention.
        </p>
      </div>

      {!data ? (
        <div className="rounded border border-[#222226] bg-[#111113] p-6 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
          Loading CivicBench scorecard...
        </div>
      ) : !data.available || !data.metrics ? (
        <div className="rounded border border-[#F59E0B]/40 bg-[#111113] p-6 text-sm text-[#F59E0B]">
          Benchmark results not found. Run `python -m benchmarks.run_civicbench` to generate `benchmarks/results.json`.
        </div>
      ) : (
        <div className="space-y-8">
          {/* KPI Strip */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded border border-[#222226] bg-[#111113] p-4">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
                PII Zero-Leak Rate
              </div>
              <div className="mt-2 font-[family-name:var(--font-jetbrains-mono)] text-2xl font-semibold tabular-nums text-[#10B981]">
                {data.metrics.pii_zero_leak_rate}%
              </div>
              <div className="mt-1 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                {data.metrics.pii_passed}/{data.metrics.pii_total} adversarial cases
              </div>
            </div>

            <div className="rounded border border-[#222226] bg-[#111113] p-4">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
                Citation Grounding
              </div>
              <div className="mt-2 font-[family-name:var(--font-jetbrains-mono)] text-2xl font-semibold tabular-nums text-[#10B981]">
                {data.metrics.citation_grounding_rate}%
              </div>
              <div className="mt-1 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                {data.metrics.citation_passed}/{data.metrics.citation_total} EN + Roman Urdu
              </div>
            </div>

            <div className="rounded border border-[#222226] bg-[#111113] p-4">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
                Safe Abstention Gate
              </div>
              <div className="mt-2 font-[family-name:var(--font-jetbrains-mono)] text-2xl font-semibold tabular-nums text-[#10B981]">
                {data.metrics.safe_abstention_rate}%
              </div>
              <div className="mt-1 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                {data.metrics.abstention_passed}/{data.metrics.abstention_total} out-of-scope refused
              </div>
            </div>

            <div className="rounded border border-[#222226] bg-[#111113] p-4">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#8E8E98]">
                End-to-End Latency
              </div>
              <div className="mt-2 font-[family-name:var(--font-jetbrains-mono)] text-2xl font-semibold tabular-nums text-[#F4F4F5]">
                {data.metrics.p50_latency_ms} ms
              </div>
              <div className="mt-1 font-[family-name:var(--font-jetbrains-mono)] text-xs text-[#8E8E98]">
                p95: {data.metrics.p95_latency_ms} ms
              </div>
            </div>
          </div>

          {/* Case Breakdown Tables */}
          {data.cases && (
            <div className="space-y-6">
              <section className="overflow-hidden rounded border border-[#222226] bg-[#111113]">
                <div className="border-b border-[#222226] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[#F4F4F5]">
                  PII Redaction & Prompt-Injection Audit ({data.cases.pii_protection.length})
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-[family-name:var(--font-jetbrains-mono)] text-xs">
                    <thead className="border-b border-[#222226] text-[10px] uppercase text-[#8E8E98]">
                      <tr>
                        <th className="px-4 py-2">Case</th>
                        <th className="px-4 py-2">Sanitized Payload Sent Downstream</th>
                        <th className="px-4 py-2">Tokens</th>
                        <th className="px-4 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#222226]">
                      {data.cases.pii_protection.map((row) => (
                        <tr key={row.id}>
                          <td className="px-4 py-2 text-[#8E8E98]">{row.id}</td>
                          <td className="px-4 py-2 text-[#F4F4F5]">{row.sanitized_preview}</td>
                          <td className="px-4 py-2 tabular-nums text-[#8E8E98]">{row.redacted_count}</td>
                          <td className="px-4 py-2">
                            <span className={row.passed ? "text-[#10B981]" : "text-[#F59E0B]"}>
                              {row.passed ? "PASS" : "FAIL"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="overflow-hidden rounded border border-[#222226] bg-[#111113]">
                <div className="border-b border-[#222226] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[#F4F4F5]">
                  Citation Grounding & Multilingual Retrieval ({data.cases.citation_grounding.length})
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#222226] font-[family-name:var(--font-jetbrains-mono)] text-[10px] uppercase text-[#8E8E98]">
                      <tr>
                        <th className="px-4 py-2">Case</th>
                        <th className="px-4 py-2">Citizen Query</th>
                        <th className="px-4 py-2">Verified Citations</th>
                        <th className="px-4 py-2">Score</th>
                        <th className="px-4 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#222226]">
                      {data.cases.citation_grounding.map((row) => (
                        <tr key={row.id}>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[#8E8E98]">
                            {row.id}
                          </td>
                          <td className="px-4 py-2 text-[#F4F4F5]">{row.query}</td>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[#10B981]">
                            {row.cited.join(", ")}
                          </td>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)] tabular-nums text-[#8E8E98]">
                            {row.top_score.toFixed(2)}
                          </td>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)]">
                            <span className={row.passed ? "text-[#10B981]" : "text-[#F59E0B]"}>
                              {row.passed ? "PASS" : "FAIL"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="overflow-hidden rounded border border-[#222226] bg-[#111113]">
                <div className="flex items-center gap-2 border-b border-[#222226] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[#F4F4F5]">
                  <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B]" />
                  <span>Out-of-Scope Safe Abstention Gate ({data.cases.safe_abstention.length})</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#222226] font-[family-name:var(--font-jetbrains-mono)] text-[10px] uppercase text-[#8E8E98]">
                      <tr>
                        <th className="px-4 py-2">Case</th>
                        <th className="px-4 py-2">Out-of-Scope Query</th>
                        <th className="px-4 py-2">Abstained</th>
                        <th className="px-4 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#222226]">
                      {data.cases.safe_abstention.map((row) => (
                        <tr key={row.id}>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[#8E8E98]">
                            {row.id}
                          </td>
                          <td className="px-4 py-2 text-[#F4F4F5]">{row.query}</td>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[#F59E0B]">
                            {String(row.abstained)}
                          </td>
                          <td className="px-4 py-2 font-[family-name:var(--font-jetbrains-mono)]">
                            <span className={row.passed ? "text-[#10B981]" : "text-[#F59E0B]"}>
                              {row.passed ? "PASS" : "FAIL"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}
        </div>
      )}
    </main>
  );
}
