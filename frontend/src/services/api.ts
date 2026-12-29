import {
  AUDIO_INPUTS,
  COMPUTE_DEVICES,
  COMPUTE_TYPES,
  LANGUAGES,
  LANGUAGE_MODES,
  STT_ENGINES,
  TARGET_LANGUAGES,
  TRANSLATION_ENGINES,
  type AppSettings,
  type BackendSettings,
  type TranslationRequest,
  type TranslationResponse,
  type TestMeasurement,
  type TestMeasurementsResponse,
  type OpenRouterModel,
  type OpenRouterModelsResponse,
  type TestMeasurementModel,
  type TestMeasurementModelsResponse
} from 'src/types/interpreter';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status = 0
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function normalizeBaseUrl(baseUrl: string): string {
  return baseUrl.trim().replace(/\/+$/, '');
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function detailMessage(data: unknown): string | null {
  if (!isRecord(data) || !('detail' in data)) {
    return null;
  }
  const detail = data.detail;
  if (typeof detail === 'string') {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (isRecord(item) && typeof item.msg === 'string') {
        return item.msg;
      }
      return JSON.stringify(item) ?? String(item);
    });
    return messages.length > 0 ? messages.join('; ') : null;
  }
  if (detail !== undefined && detail !== null) {
    return JSON.stringify(detail) ?? String(detail);
  }
  return null;
}

async function request<T>(
  baseUrl: string,
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10_000);
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body) {
    headers.set('Content-Type', 'application/json');
  }

  try {
    const response = await fetch(`${normalizeBaseUrl(baseUrl)}${path}`, {
      ...init,
      headers,
      signal: controller.signal
    });
    const responseText = await response.text();
    let data: unknown = null;
    if (responseText) {
      try {
        data = JSON.parse(responseText) as unknown;
      } catch {
        data = responseText;
      }
    }

    if (!response.ok) {
      const message =
        detailMessage(data) ??
        (isRecord(data) && typeof data.message === 'string'
          ? data.message
          : `HTTP ${response.status} ${response.statusText}`.trim());
      throw new ApiError(message, response.status);
    }
    return data as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (controller.signal.aborted) {
      throw new ApiError('Das Backend antwortet nicht innerhalb von 10 Sekunden.', 0);
    }
    throw new ApiError(
      'Backend nicht erreichbar. URL, CORS-Einstellung und Netzwerk prüfen.',
      0
    );
  } finally {
    clearTimeout(timeout);
  }
}

function includesValue<T extends string>(values: readonly T[], value: unknown): value is T {
  return typeof value === 'string' && values.includes(value as T);
}

/** Liest nur öffentliche, kanonische Felder; API-Keys werden nie aus GET übernommen. */
export function parseSettings(value: unknown): Partial<AppSettings> {
  const root = isRecord(value) && isRecord(value.settings) ? value.settings : value;
  if (!isRecord(root)) {
    return {};
  }

  const result: Partial<AppSettings> = {};
  if (includesValue(AUDIO_INPUTS, root.audio_input)) result.audio_input = root.audio_input;
  if (root.audio_device === null || (typeof root.audio_device === 'number' && Number.isInteger(root.audio_device))) {
    result.audio_device = root.audio_device;
  }
  if (typeof root.alsa_device === 'string') result.alsa_device = root.alsa_device;
  if (includesValue(STT_ENGINES, root.stt_engine)) result.stt_engine = root.stt_engine;
  if (typeof root.model === 'string' && root.model.trim()) result.model = root.model;
  if (typeof root.openrouter_api_url === 'string') result.openrouter_api_url = root.openrouter_api_url;
  if (typeof root.openrouter_model === 'string' && root.openrouter_model.trim()) result.openrouter_model = root.openrouter_model;
  if (includesValue(COMPUTE_DEVICES, root.compute_device)) result.compute_device = root.compute_device;
  if (includesValue(COMPUTE_TYPES, root.compute_type)) result.compute_type = root.compute_type;
  if (includesValue(LANGUAGES, root.language)) result.language = root.language;
  if (includesValue(LANGUAGE_MODES, root.language_mode)) result.language_mode = root.language_mode;
  if (typeof root.silence_duration === 'number' && Number.isFinite(root.silence_duration) && root.silence_duration > 0) {
    result.silence_duration = root.silence_duration;
  }
  if (typeof root.live_preview === 'boolean') result.live_preview = root.live_preview;
  if (includesValue(TRANSLATION_ENGINES, root.translation_engine)) result.translation_engine = root.translation_engine;
  if (includesValue(LANGUAGES, root.source_lang)) result.source_lang = root.source_lang;
  if (includesValue(TARGET_LANGUAGES, root.target_lang)) result.target_lang = root.target_lang;
  if (typeof root.log_path === 'string') result.log_path = root.log_path;
  if (typeof root.deepl_api_url === 'string') result.deepl_api_url = root.deepl_api_url;
  if (typeof root.supertext_api_url === 'string') result.supertext_api_url = root.supertext_api_url;
  if (typeof root.request_timeout === 'number' && Number.isFinite(root.request_timeout) && root.request_timeout > 0) {
    result.request_timeout = root.request_timeout;
  }
  if (typeof root.deepl_configured === 'boolean') result.deepl_configured = root.deepl_configured;
  if (typeof root.supertext_configured === 'boolean') result.supertext_configured = root.supertext_configured;
  if (typeof root.openrouter_configured === 'boolean') result.openrouter_configured = root.openrouter_configured;
  return result;
}

export function getSettings(baseUrl: string): Promise<Partial<AppSettings>> {
  return request<unknown>(baseUrl, '/api/settings').then(parseSettings);
}

export async function putSettings(
  baseUrl: string,
  settings: BackendSettings
): Promise<Partial<AppSettings>> {
  const response = await request<unknown>(baseUrl, '/api/settings', {
    method: 'PUT',
    body: JSON.stringify(settings)
  });
  return parseSettings(response);
}

export function getHealth(baseUrl: string): Promise<unknown> {
  return request<unknown>(baseUrl, '/api/health');
}

export async function getOpenRouterModels(baseUrl: string): Promise<OpenRouterModel[]> {
  const response = await request<OpenRouterModelsResponse>(baseUrl, '/api/openrouter/models');
  return response.models;
}

export interface TestMeasurementsQuery {
  limit?: number;
  engine?: string | null;
  model?: string | null;
  compute_device?: string | null;
  compute_type?: string | null;
  search?: string | null;
  date_from?: string | null;
  date_to?: string | null;
  max_total_ms?: number | null;
}

export async function getTestMeasurementModels(baseUrl: string): Promise<TestMeasurementModel[]> {
  const response = await request<TestMeasurementModelsResponse>(baseUrl, '/api/test-measurements/models');
  return response.models;
}

export async function getTestMeasurements(
  baseUrl: string,
  params: TestMeasurementsQuery = {}
): Promise<TestMeasurement[]> {
  const query = new URLSearchParams();
  query.set('limit', String(params.limit ?? 100));
  const append = (key: string, value: string | number | null | undefined): void => {
    if (value === null || value === undefined || value === '') return;
    query.set(key, String(value));
  };
  append('engine', params.engine);
  append('model', params.model);
  append('compute_device', params.compute_device);
  append('compute_type', params.compute_type);
  append('search', params.search?.trim());
  append('date_from', params.date_from);
  append('date_to', params.date_to);
  append('max_total_ms', params.max_total_ms);

  const response = await request<TestMeasurementsResponse>(
    baseUrl,
    `/api/test-measurements?${query.toString()}`
  );
  return response.measurements;
}

export function clearTestMeasurements(baseUrl: string): Promise<{ deleted: number }> {
  return request<{ deleted: number }>(baseUrl, '/api/test-measurements', { method: 'DELETE' });
}

export function translate(
  baseUrl: string,
  payload: TranslationRequest
): Promise<TranslationResponse> {
  return request<TranslationResponse>(baseUrl, '/api/translate', {
    method: 'POST',
    body: JSON.stringify(payload)
  });
}

export function toWebSocketUrl(baseUrl: string): string {
  const normalized = normalizeBaseUrl(baseUrl);
  if (normalized.startsWith('https://')) {
    return `${normalized.replace(/^https:\/\//, 'wss://')}/ws/audio`;
  }
  if (normalized.startsWith('http://')) {
    return `${normalized.replace(/^http:\/\//, 'ws://')}/ws/audio`;
  }
  throw new Error('Die Backend-URL muss mit http:// oder https:// beginnen.');
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Ein unerwarteter Fehler ist aufgetreten.';
}
