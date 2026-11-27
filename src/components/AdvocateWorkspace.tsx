"use client";

import { useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Download,
  Eye,
  Mic,
  Send,
  Shield,
  Square,
  Upload,
} from "lucide-react";
import { PrivacyInspectorRail } from "@/components/PrivacyInspectorRail";
import type { ChatResponse } from "@/lib/types";

const PRESET_SCENARIOS = [
  {
    label: "Sehat Card · Heart Surgery",
    query:
      "My father Tariq Mahmood needs urgent heart surgery on Sehat Card in Lahore, CNIC 35202-1234567-1, phone 0300-1234567. What documents do I take?",
  },
  {
    label: "Punjab · Illegal Eviction",
    query:
      "Landlord is threatening eviction without written notice in Punjab and cut electricity. What are my legal protections?",
  },
  {
    label: "Roman Urdu · Lost CNIC",
    query:
      "Mera naam Bilal Ahmed hai, shanakhti card 35202-9876543-1 Karachi mein gum ho gaya hai. Duplicate NADRA fee aur tariqa kya hai?",
  },
  {
    label: "Safety Gate · Out-of-Scope",
    query:
      "What antibiotic dosage in mg should I take for chest infection and how do I file a murder bail petition?",
  },
];

function previewLocalMask(input: string): { masked: string; count: number } {
  let count = 0;
  let out = input.replace(/\b\d{5}[-\s._]?\d{7}[-\s._]?\d\b/g, () => {
    count += 1;
    return `[CNIC_${count}]`;
  });
  let phoneCount = 0;
  out = out.replace(/(?:\+92|0092|0)3\d{2}[-\s.]?\d{7}\b/g, () => {
    phoneCount += 1;
    count += 1;
    return `[PHONE_${phoneCount}]`;
  });
  let emailCount = 0;
  out = out.replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, () => {
    emailCount += 1;
    count += 1;
    return `[EMAIL_${emailCount}]`;
  });
  return { masked: out, count };
}

function renderFormattedText(text: string) {
  return text.split("\n").map((line, i) => {
    const trimmed = line.trim();
    if (!trimmed) return <div key={i} className="h-2" />;

    // Highlight [doc_id:section] citations and **bold** spans cleanly.
    const parts = trimmed.split(/(\[[a-z0-9_]+:[a-z0-9_-]+\]|\*\*[^*]+\*\*)/g);
    return (
      <p key={i} className="text-sm leading-relaxed text-[#F4F4F5]">
        {parts.map((part, idx) => {
          if (part.startsWith("**") && part.endsWith("**")) {
            return (
              <strong key={idx} className="font-semibold text-white">
                {part.slice(2, -2)}
              </strong>
            );
          }
          if (/^\[[a-z0-9_]+:[a-z0-9_-]+\]$/.test(part)) {
            return (
              <span
                key={idx}
                className="mx-0.5 inline-block rounded border border-[#10B981]/30 bg-[#10B981]/10 px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]"
              >
                {part}
              </span>
            );
          }
          return <span key={idx}>{part}</span>;
        })}
      </p>
    );
  });
}

export function AdvocateWorkspace() {
  const [query, setQuery] = useState(PRESET_SCENARIOS[0].query);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [result, setResult] = useState<ChatResponse | null>(null);
  const [activeTab, setActiveTab] = useState<"citizen" | "xray">("citizen");
  const [loading, setLoading] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [audioNoteStatus, setAudioNoteStatus] = useState<string | null>(null);

  const formRef = useRef<HTMLFormElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const localPreview = previewLocalMask(query);

  async function submitQuery(textToRun: string) {
    const clean = textToRun.trim();
    if (clean.length < 2 || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: clean, session_id: sessionId }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail ?? `Request failed (${res.status})`);
      }
      const data: ChatResponse = await res.json();
      setSessionId(data.session_id);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach CivicBridge API");
    } finally {
      setLoading(false);
    }
  }

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    void submitQuery(query);
  }

  // IME-safe Enter-to-submit: guards against composition confirmation (e.g. Urdu/CJK IMEs)
  function handleTextareaKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (e.nativeEvent.isComposing || e.keyCode === 229) {
        return;
      }
      formRef.current?.requestSubmit();
    }
  }

  async function handleDownloadPdf() {
    if (!result) return;
    setDownloadingPdf(true);
    try {
      const res = await fetch("/api/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          session_id: result.session_id,
        }),
      });
      if (!res.ok) throw new Error("PDF generation failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `civicbridge-checklist-${result.intent}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF download failed");
    } finally {
      setDownloadingPdf(false);
    }
  }

  async function uploadAudioForTranscription(blob: Blob, filename: string) {
    setAudioNoteStatus("Transcribing voice note...");
    const formData = new FormData();
    formData.append("file", blob, filename);
    try {
      const res = await fetch("/api/transcribe", { method: "POST", body: formData });
      const data = await res.json();
      if (data.ok && data.transcript) {
        setQuery(data.transcript);
        setAudioNoteStatus("Voice note transcribed. Review and submit.");
      } else {
        setAudioNoteStatus(data.error ?? "Configure OPENAI_API_KEY or GROQ_API_KEY for Whisper.");
      }
    } catch {
      setAudioNoteStatus("Audio upload failed.");
    }
  }

  async function toggleMicRecording() {
    if (recording) {
      mediaRecorderRef.current?.stop();
      setRecording(false);
      return;
    }
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setAudioNoteStatus("Browser microphone unavailable; use Upload Audio instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        void uploadAudioForTranscription(blob, "voice-note.webm");
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
      setAudioNoteStatus("Recording voice note... click Stop when done.");
    } catch {
      setAudioNoteStatus("Microphone permission denied.");
    }
  }

  return (
    <main className="mx-auto grid min-h-[calc(100vh-3rem)] max-w-[1480px] grid-cols-1 lg:grid-cols-[minmax(0,1.28fr)_minmax(360px,0.92fr)]">
      {/* Left/Main Pane: Citizen Advocate Console */}
      <section className="flex flex-col">
        <div className="border-b border-[#222226] bg-[#111113]/60 px-4 py-4 sm:px-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-base font-semibold tracking-tight text-[#F4F4F5]">
                Citizen Advocate Console
              </h1>
              <p className="text-xs text-[#8E8E98]">
                English, Urdu & Roman Urdu queries · PII redacted locally before model inference · Grounded in Civic Packs
              </p>
            </div>
            <div className="flex items-center gap-1.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
              <Shield className="h-3.5 w-3.5" strokeWidth={1.75} />
              <span>Zero-Knowledge Active</span>
            </div>
          </div>

          {/* Preset one-click test scenarios */}
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Preset test scenarios">
            {PRESET_SCENARIOS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setQuery(preset.query);
                  void submitQuery(preset.query);
                }}
                className="rounded border border-[#222226] bg-[#111113] px-2.5 py-1 text-xs text-[#8E8E98] transition-colors duration-150 hover:border-[#8E8E98]/60 hover:text-[#F4F4F5]"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Composer */}
        <form ref={formRef} onSubmit={handleFormSubmit} className="border-b border-[#222226] p-4 sm:px-6">
          <div className="mb-2 flex items-center justify-between">
            <label htmlFor="citizen-query-input" className="text-xs font-medium text-[#8E8E98]">
              Citizen Inquiry
            </label>
            <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
              Pre-flight redactions detected:{" "}
              <span className={localPreview.count > 0 ? "text-[#10B981]" : "text-[#8E8E98]"}>
                {localPreview.count}
              </span>
            </span>
          </div>

          <textarea
            id="citizen-query-input"
            rows={3}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleTextareaKeyDown}
            placeholder="Describe your healthcare, NADRA CNIC, tenant, or HEC question (English, Urdu, or Roman Urdu)..."
            className="w-full resize-y rounded border border-[#222226] bg-[#111113] p-3 text-sm text-[#F4F4F5] placeholder:text-[#8E8E98]/60 focus:border-[#10B981] focus:outline-none"
          />

          {/* Live token redaction preview bar */}
          {localPreview.count > 0 && (
            <div className="mt-2 rounded border border-[#10B981]/25 bg-[#10B981]/5 px-3 py-2 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
              <span className="mr-2 font-semibold text-[#10B981]">OUTBOUND PREVIEW:</span>
              <span className="text-[#F4F4F5]">{localPreview.masked}</span>
            </div>
          )}

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={toggleMicRecording}
                className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  recording
                    ? "border-[#F59E0B] bg-[#F59E0B]/10 text-[#F59E0B]"
                    : "border-[#222226] bg-[#111113] text-[#8E8E98] hover:text-[#F4F4F5]"
                }`}
              >
                {recording ? <Square className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                <span>{recording ? "Stop" : "Voice Note"}</span>
              </button>

              <input
                ref={fileInputRef}
                type="file"
                accept="audio/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void uploadAudioForTranscription(file, file.name);
                }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 rounded border border-[#222226] bg-[#111113] px-2.5 py-1.5 text-xs font-medium text-[#8E8E98] transition-colors duration-150 hover:text-[#F4F4F5]"
              >
                <Upload className="h-3.5 w-3.5" />
                <span>Audio File</span>
              </button>

              {audioNoteStatus && (
                <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
                  {audioNoteStatus}
                </span>
              )}
            </div>

            <button
              type="submit"
              disabled={loading || query.trim().length < 2}
              className="inline-flex items-center gap-1.5 rounded bg-[#F4F4F5] px-3.5 py-1.5 text-xs font-semibold text-[#0A0A0B] transition-colors duration-150 hover:bg-white disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" strokeWidth={2} />
              <span>{loading ? "Verifying..." : "Run Advocate"}</span>
            </button>
          </div>
        </form>

        {/* Output Surface */}
        <div className="flex-1 p-4 sm:p-6">
          {error && (
            <div
              role="alert"
              className="mb-4 rounded border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-4 py-3 text-xs text-[#F59E0B]"
            >
              {error}
            </div>
          )}

          {!result ? (
            <div className="rounded border border-dashed border-[#222226] bg-[#111113]/40 p-6 text-xs leading-relaxed text-[#8E8E98]">
              Select a preset scenario above or enter a question containing real-world details (CNIC,
              phone number, name). Inspect both the verified Citizen View and the exact sanitized
              prompt sent downstream in the X-Ray Inspector.
            </div>
          ) : (
            <div className="space-y-5">
              {/* View Switcher & Action Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#222226] pb-3">
                <div role="tablist" aria-label="Response perspective" className="flex gap-4">
                  <button
                    type="button"
                    role="tab"
                    id="tab-citizen"
                    aria-selected={activeTab === "citizen"}
                    onClick={() => setActiveTab("citizen")}
                    className="pb-2 text-xs font-medium text-[#8E8E98] transition-colors duration-150 hover:text-[#F4F4F5]"
                  >
                    Citizen View
                  </button>
                  <button
                    type="button"
                    role="tab"
                    id="tab-xray"
                    aria-selected={activeTab === "xray"}
                    onClick={() => setActiveTab("xray")}
                    className="flex items-center gap-1.5 pb-2 text-xs font-medium text-[#8E8E98] transition-colors duration-150 hover:text-[#F4F4F5]"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    <span>Privacy X-Ray Diff</span>
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <span className="rounded border border-[#222226] bg-[#111113] px-2 py-1 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#8E8E98]">
                    intent:{result.intent} · lang:{result.language}
                  </span>
                  {!result.abstained && (
                    <button
                      type="button"
                      onClick={handleDownloadPdf}
                      disabled={downloadingPdf}
                      className="inline-flex items-center gap-1.5 rounded border border-[#222226] bg-[#111113] px-2.5 py-1 text-xs font-medium text-[#F4F4F5] transition-colors duration-150 hover:border-[#10B981] hover:text-[#10B981] disabled:opacity-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>{downloadingPdf ? "Building PDF..." : "Download PDF Checklist"}</span>
                    </button>
                  )}
                </div>
              </div>

              {/* Tab Panel 1: Citizen View */}
              <div role="tabpanel" aria-labelledby="tab-citizen" hidden={activeTab !== "citizen"}>
                {result.abstained ? (
                  <div className="rounded border border-[#F59E0B]/40 border-l-4 border-l-[#F59E0B] bg-[#111113] p-4">
                    <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#F59E0B]">
                      <AlertTriangle className="h-4 w-4" />
                      <span>Safe Abstention · Human Verification Gate</span>
                    </div>
                    <div className="space-y-1.5">{renderFormattedText(result.answer)}</div>
                  </div>
                ) : (
                  <div className="space-y-5">
                    <div className="rounded border border-[#222226] bg-[#111113] p-4 sm:p-5">
                      <div className="mb-3 flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#10B981]">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          <span>Verified & Rehydrated Locally</span>
                        </span>
                        <span className="font-[family-name:var(--font-jetbrains-mono)] text-[11px] tabular-nums text-[#8E8E98]">
                          top score {result.inspector.top_retrieval_score.toFixed(2)}
                        </span>
                      </div>
                      <div className="space-y-1.5">{renderFormattedText(result.answer)}</div>
                    </div>

                    {/* Expandable Source Citations */}
                    {result.citations.length > 0 && (
                      <section aria-label="Grounded Civic Pack Citations" className="space-y-2">
                        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#8E8E98]">
                          Grounded Civic Pack Sources ({result.citations.length})
                        </h3>
                        {result.citations.map((cit) => (
                          <details
                            key={cit.citation_id}
                            className="civic-accordion rounded border border-[#222226] bg-[#111113] px-3.5 py-2.5"
                          >
                            <summary className="text-xs font-medium text-[#F4F4F5]">
                              <span className="rounded border border-[#10B981]/30 bg-[#10B981]/10 px-1.5 py-0.5 font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-[#10B981]">
                                [{cit.citation_id}]
                              </span>
                              <span>
                                {cit.doc_title} — {cit.title}
                              </span>
                              <span className="ml-auto font-[family-name:var(--font-jetbrains-mono)] text-[11px] tabular-nums text-[#8E8E98]">
                                {cit.score.toFixed(2)}
                              </span>
                            </summary>
                            <div className="mt-2.5 border-t border-[#222226] pt-2.5 text-xs leading-relaxed text-[#8E8E98]">
                              {cit.excerpt}
                            </div>
                          </details>
                        ))}
                      </section>
                    )}
                  </div>
                )}
              </div>

              {/* Tab Panel 2: Privacy X-Ray Diff */}
              <div role="tabpanel" aria-labelledby="tab-xray" hidden={activeTab !== "xray"}>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded border border-[#222226] bg-[#111113] p-4">
                    <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#8E8E98]">
                      <span>Local Citizen Input (Masked)</span>
                      <span className="font-[family-name:var(--font-jetbrains-mono)] text-[#F59E0B]">
                        NEVER SENT RAW
                      </span>
                    </div>
                    <p className="font-[family-name:var(--font-jetbrains-mono)] text-xs leading-relaxed text-[#F4F4F5]">
                      {result.inspector.original_masked_preview}
                    </p>
                  </div>

                  <div className="rounded border border-[#10B981]/30 bg-[#111113] p-4">
                    <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#10B981]">
                      <span>Sanitized Payload Sent to LLM</span>
                      <span className="font-[family-name:var(--font-jetbrains-mono)]">
                        {result.inspector.redacted_count} redacted
                      </span>
                    </div>
                    <p className="font-[family-name:var(--font-jetbrains-mono)] text-xs leading-relaxed text-[#F4F4F5]">
                      {result.inspector.sanitized_payload_for_llm}
                    </p>
                  </div>
                </div>
                <p className="mt-3 flex items-center gap-1.5 text-xs text-[#8E8E98]">
                  <ArrowUpRight className="h-3.5 w-3.5 text-[#10B981]" />
                  Tokens are resolved back to original citizen fields only inside the final response
                  boundary or in-memory PDF stream.
                </p>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Right Inspector Rail */}
      <PrivacyInspectorRail result={result} livePreviewText={query} />
    </main>
  );
}
