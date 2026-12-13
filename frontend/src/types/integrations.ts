export type ServiceHealthState =
  | 'CONFIGURED_AND_HEALTHY'
  | 'CONFIGURED_BUT_UNAVAILABLE'
  | 'NOT_CONFIGURED';

export interface IntegrationStatusResponse {
  ai_reasoning: ServiceHealthState;
  rag: ServiceHealthState;
  language: ServiceHealthState;
}

export interface RetrievedChunk {
  text: string;
  source_id: string;
  document_title: string;
  source_url: string;
  page_number?: number | null;
  verification_status: string;
  score?: number | null;
}

export interface AiCitation {
  source_id: string;
  title: string;
  url: string;
  page_number?: number | null;
  verification_status: string;
}

export interface AssistantQueryRequest {
  question: string;
  scheme_id?: string | null;
  top_k?: number;
}

export interface AssistantQueryResponse {
  question: string;
  scheme_id?: string | null;
  answer: string | null;
  explanation_available: boolean;
  rag_available: boolean;
  citations: AiCitation[];
  retrieved_sources: RetrievedChunk[];
  limitations: string[];
  authoritative_eligibility_decision: boolean;
}

export interface LanguageCapabilitiesResponse {
  supported_languages: string[];
  stt_available: boolean;
  translation_available: boolean;
  tts_available: boolean;
}

export interface SttTranscribeRequest {
  language: 'en' | 'hi' | 'kn';
  audio_base64: string;
  audio_format: 'wav' | 'mp3' | 'ogg' | 'webm';
  consent_granted: boolean;
}

export interface SttTranscribeResponse {
  transcript: string;
  language: string;
  requires_confirmation: boolean;
}

export interface TranslateRequest {
  text: string;
  source_language: 'en' | 'hi' | 'kn';
  target_language: 'en' | 'hi' | 'kn';
}

export interface TranslateResponse {
  translated_text: string;
}

export interface TtsSynthesizeRequest {
  text: string;
  language: 'en' | 'hi' | 'kn';
}

export interface TtsSynthesizeResponse {
  audio_base64: string;
  content_type: string;
}
