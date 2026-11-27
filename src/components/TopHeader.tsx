"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import type { HealthResponse } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Advocate Console" },
  { href: "/packs", label: "Civic Packs" },
  { href: "/benchmarks", label: "CivicBench" },
];

export function TopHeader() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: HealthResponse | null) => {
        if (active && data) setHealth(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const tgState = health?.channels.telegram;
  const tgActive = tgState === "active";

  return (
    <header className="sticky top-0 z-30 border-b border-[#222226] bg-[#0A0A0B]/95 backdrop-blur-sm">
      <div className="mx-auto flex h-12 max-w-[1480px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link
            href="/"
            className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#F4F4F5] transition-colors duration-150 hover:text-white"
          >
            <ShieldCheck className="h-4 w-4 text-[#10B981]" strokeWidth={1.75} />
            <span>CIVICBRIDGE</span>
            <span className="rounded border border-[#222226] bg-[#111113] px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] font-normal text-[#8E8E98]">
              ZK-v1.0
            </span>
          </Link>

          <nav aria-label="Primary" className="flex h-12 items-stretch gap-1">
            {NAV_ITEMS.map((item) => {
              const isCurrent = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isCurrent ? "page" : undefined}
                  className={`relative flex items-center px-2.5 text-xs font-medium transition-colors duration-150 ${
                    isCurrent
                      ? "text-[#F4F4F5]"
                      : "text-[#8E8E98] hover:text-[#F4F4F5]"
                  }`}
                >
                  {item.label}
                  {isCurrent && (
                    <span
                      aria-hidden="true"
                      className="absolute inset-x-2.5 bottom-0 h-[2px] bg-[#10B981]"
                    />
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="hidden items-center gap-2 md:flex">
          <span className="inline-flex items-center gap-1.5 rounded border border-[#222226] bg-[#111113] px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#F4F4F5]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
            Web Sandbox: Active
          </span>
          <span className="inline-flex items-center gap-1.5 rounded border border-[#222226] bg-[#111113] px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                tgActive ? "bg-[#10B981]" : "bg-[#F59E0B]"
              }`}
            />
            Telegram Webhook: {tgActive ? "Active" : "Ready for Token"}
          </span>
          {health && (
            <span className="hidden rounded border border-[#222226] bg-[#111113] px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98] xl:inline-flex">
              Vault: {health.channels.vault_backend}
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
