export interface ChannelStatus {
  web_sandbox: string;
  telegram: string;
  whatsapp: string;
  vault_backend: string;
  retriever_backend: string;
  llm_mode: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  channels: ChannelStatus;
  packs_loaded: number;
  indexed_sections: number;
}

export interface CitationItem {
  citation_id: string;
  doc_id: string;
  section: string;
  title: string;
  doc_title: string;
  excerpt: string;
  score: number;
}

export interface TokenMetadata {
  token: string;
  category: string;
  masked_preview: string;
}

export interface NodeTrace {
  node: string;
  latency_ms: number;
  detail: string;
}

export interface RetrievedExcerpt {
  citation_id: string;
  title: string;
  score: number;
  bm25_score: number;
  cosine_score: number;
  content: string;
}

export interface InspectorPayload {
  session_id: string;
  sanitized_payload_for_llm: string;
  original_masked_preview: string;
  redacted_count: number;
  tokens: TokenMetadata[];
  vault_backend: string;
  ttl_seconds: number;
  vault_snapshot: Record<string, string>;
  llm_mode: string;
  llm_prompt: string;
  total_latency_ms: number;
  top_retrieval_score: number;
  stripped_invalid_citations: string[];
  node_traces: NodeTrace[];
  retrieved_excerpts: RetrievedExcerpt[];
}

export interface ChatResponse {
  session_id: string;
  language: string;
  intent: string;
  answer: string;
  abstained: boolean;
  abstention_reason: string | null;
  citations: CitationItem[];
  inspector: InspectorPayload;
}

export interface CivicPackSection {
  citation_id: string;
  doc_id: string;
  section: string;
  title: string;
  doc_title: string;
  category: string;
  content: string;
}

export interface CivicPackItem {
  pack_id: string;
  name: string;
  version: string;
  jurisdiction: string;
  languages: string[];
  description: string;
  is_template: boolean;
  helplines: Record<string, string>;
  allowed_portals: { domain: string; url: string; label: string }[];
  sections: CivicPackSection[];
  raw_manifest_yaml: string;
  raw_sample_md: string;
}
