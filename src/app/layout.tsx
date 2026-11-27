import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { TopHeader } from "@/components/TopHeader";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "CivicBridge — Zero-Knowledge Civic, Legal & Healthcare Navigation",
  description:
    "Privacy-first, multilingual citizen navigation console with deterministic PII tokenization, verified Civic Pack citations, and safe abstention.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <head>
        <meta name="color-scheme" content="dark" />
      </head>
      <body className="min-h-screen bg-[#0A0A0B] font-[family-name:var(--font-inter)] text-[#F4F4F5] antialiased selection:bg-[#10B981]/25 selection:text-[#F4F4F5]">
        <TopHeader />
        {children}
      </body>
    </html>
  );
}
