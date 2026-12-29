export const AUDIO_INPUTS = ['stream', 'pyaudio', 'alsa'] as const;
export const STT_ENGINES = ['local', 'openrouter'] as const;
export const WHISPER_MODELS = [
  'tiny',
  'base',
  'small',
  'medium',
  'large-v3',
  'large-v3-turbo'
] as const;
export const COMPUTE_DEVICES = ['cpu', 'cuda'] as const;
export const COMPUTE_TYPES = ['int8', 'float16', 'float32'] as const;
// Intersection of the Qwen3-ASR main languages and Supertext-supported languages.
export const LANGUAGE_CODES = [
  'zh', 'en', 'de', 'fr', 'es', 'pt', 'id', 'it', 'ko', 'ru',
  'th', 'vi', 'ja', 'tr', 'nl', 'sv', 'da', 'fi', 'pl', 'cs',
  'el', 'hu', 'ro'
] as const;
export type LanguageCode = (typeof LANGUAGE_CODES)[number];
export const LANGUAGE_NAMES: Record<LanguageCode, string> = {
  zh: 'Chinesisch', en: 'Englisch', de: 'Deutsch', fr: 'Französisch',
  es: 'Spanisch', pt: 'Portugiesisch', id: 'Indonesisch', it: 'Italienisch',
  ko: 'Koreanisch', ru: 'Russisch', th: 'Thai', vi: 'Vietnamesisch',
  ja: 'Japanisch', tr: 'Türkisch', nl: 'Niederländisch', sv: 'Schwedisch',
  da: 'Dänisch', fi: 'Finnisch', pl: 'Polnisch', cs: 'Tschechisch',
  el: 'Griechisch', hu: 'Ungarisch', ro: 'Rumänisch'
};
export function languageName(code: string): string {
  return LANGUAGE_NAMES[code as LanguageCode] ?? code;
}
export const LANGUAGES = ['auto', ...LANGUAGE_CODES] as const;
export const TARGET_LANGUAGES = LANGUAGE_CODES;
export const LANGUAGE_MODES = ['auto', 'manual'] as const;
export const TRANSLATION_ENGINES = [
  'none',
  'argos',
  'opus-mt',
  'deepl',
  'supertext'
] as const;

export type AudioInput = (typeof AUDIO_INPUTS)[number];
export type STTEngine = (typeof STT_ENGINES)[number];
/** Local model names/paths and remote STT IDs are intentionally free text. */
export type WhisperModel = string;
export type ComputeDevice = (typeof COMPUTE_DEVICES)[number];
export type ComputeType = (typeof COMPUTE_TYPES)[number];
export type Language = (typeof LANGUAGES)[number];
export type TargetLanguage = (typeof TARGET_LANGUAGES)[number];
export type LanguageMode = (typeof LANGUAGE_MODES)[number];
export type TranslationEngine = (typeof TRANSLATION_ENGINES)[number];
export const THEME_MODES = ['system', 'dark', 'light'] as const;
export type ThemeMode = (typeof THEME_MODES)[number];
export type RuntimeStatus = 'stopped' | 'connecting' | 'running' | 'stopping' | 'error';
export type HealthStatus = 'unknown' | 'online' | 'offline';

/** Kanonische Felder, die mit dem Backend ausgetauscht werden. */
export interface BackendSettings {
  audio_input: AudioInput;
  audio_device: number | null;
  alsa_device: string;
  stt_engine: STTEngine;
  model: WhisperModel;
  openrouter_api_url: string;
  openrouter_model: string;
  compute_device: ComputeDevice;
  compute_type: ComputeType;
  language: Language;
  language_mode: LanguageMode;
  silence_duration: number;
  live_preview: boolean;
  test_mode: boolean;
  translation_engine: TranslationEngine;
  source_lang: Language;
  target_lang: TargetLanguage;
  log_path: string;
  deepl_api_url: string;
  supertext_api_url: string;
  request_timeout: number;
  deepl_api_key?: string;
  supertext_api_key?: string;
  openrouter_api_key?: string;
}

/** Frontend-Erweiterungen; backend_url gehört bewusst nicht hierher. */
export interface AppSettings extends BackendSettings {
  deepl_api_key: string;
  supertext_api_key: string;
  openrouter_api_key: string;
  deepl_configured: boolean;
  supertext_configured: boolean;
  openrouter_configured: boolean;
  /** Frontend-only display preferences; never sent to the backend. */
  theme: ThemeMode;
  transcript_show_translation: boolean;
  transcript_original_color: string;
  transcript_translation_color: string;
  transcript_background_color: string;
  /** Frontend-only transcript font size in pixels (12–32). */
  transcript_font_size: number;
}

export interface TranscriptBlock {
  id: number;
  text: string;
  translation: string;
  sourceLang: string;
  targetLang: string;
  engine: string;
  timestamp?: string;
  timing?: TimingInfo;
}

export interface TranslationRequest {
  text: string;
  source_lang?: Language;
  target_lang?: TargetLanguage;
}

export interface TranslationResponse {
  type?: 'transcription';
  /** Originaltext laut Backend-Vertrag. */
  text: string;
  /** Übersetzter Text laut Backend-Vertrag. */
  translation: string;
  source_lang: string;
  target_lang: string;
  engine: string;
  timing?: TimingInfo;
}

export interface TimingInfo {
  recording_start?: string | null;
  transcription: string;
  translation_end: string;
  transcription_duration_ms: number | null;
  translation_duration_ms: number;
  total_duration_ms: number | null;
}

export interface TestMeasurement {
  id: number;
  created_at: string;
  text: string;
  translation: string;
  source_lang: string;
  target_lang: string;
  recording_start?: string | null;
  transcription: string;
  translation_end: string;
  transcription_duration_ms: number | null;
  translation_duration_ms: number;
  total_duration_ms: number | null;
  model: string;
  compute_device: string;
  compute_type: string;
  language: string;
  silence_duration: number;
  translation_engine: string;
  settings: Record<string, unknown>;
}

export interface TestMeasurementsResponse {
  measurements: TestMeasurement[];
}

export interface OpenRouterModel {
  id: string;
  name: string;
}

export interface OpenRouterModelsResponse {
  models: OpenRouterModel[];
}

export interface TestMeasurementModel {
  model: string;
  stt_engine: STTEngine;
}

export interface TestMeasurementModelsResponse {
  models: TestMeasurementModel[];
}

export interface TranscriptionEvent {
  type: 'transcription';
  text: string;
  source_lang: string;
  target_lang: string;
  translation: string;
  engine: string;
  timestamp?: string;
  warning?: string;
  timing?: TimingInfo;
}

export interface StatusEvent {
  type: 'status';
  status: string;
}

export interface ErrorEvent {
  type: 'error';
  message: string;
}

export interface PreviewEvent {
  type: 'preview';
  text: string;
}

export type ServerEvent = TranscriptionEvent | StatusEvent | ErrorEvent | PreviewEvent;

export interface StartControl {
  type: 'start';
  audio: 'stream' | 'native';
  /** Kanonische Settings ohne backend_url, sample_rate oder read-only Flags. */
  settings?: BackendSettings;
  /** False for conversation-only direction changes; defaults to true. */
  persist_settings?: boolean;
}

export interface StopControl {
  type: 'stop';
}

export interface SettingsControl {
  type: 'settings';
  /** Runtime-only language/direction changes; not persisted to disk. */
  settings: Partial<BackendSettings>;
}

export type AudioControl = StartControl | StopControl | SettingsControl;

export const DEFAULT_BACKEND_URL = 'http://127.0.0.1:8000';

export const DEFAULT_SETTINGS: AppSettings = {
  audio_input: 'stream',
  audio_device: null,
  alsa_device: 'pulse',
  stt_engine: 'local',
  model: 'small',
  openrouter_api_url: 'https://openrouter.ai/api/v1',
  openrouter_model: 'openai/whisper-1',
  compute_device: 'cpu',
  compute_type: 'int8',
  language: 'auto',
  language_mode: 'auto',
  silence_duration: 0.3,
  live_preview: false,
  test_mode: false,
  translation_engine: 'argos',
  source_lang: 'auto',
  target_lang: 'fr',
  log_path: 'protokoll.txt',
  deepl_api_url: 'https://api-free.deepl.com/v2/translate',
  supertext_api_url: 'https://api.supertext.com/v1',
  request_timeout: 30,
  deepl_api_key: '',
  supertext_api_key: '',
  openrouter_api_key: '',
  deepl_configured: false,
  supertext_configured: false,
  openrouter_configured: false,
  theme: 'system',
  transcript_show_translation: true,
  transcript_original_color: '',
  transcript_translation_color: '',
  transcript_background_color: '',
  transcript_font_size: 16
};
