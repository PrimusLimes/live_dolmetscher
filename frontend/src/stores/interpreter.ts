import { reactive } from 'vue';
import {
  errorMessage,
  getHealth,
  getSettings,
  putSettings,
  toWebSocketUrl,
  translate
} from 'src/services/api';
import { BrowserPcmRecorder } from 'src/services/audioRecorder';
import {
  DEFAULT_BACKEND_URL,
  DEFAULT_SETTINGS,
  type AppSettings,
  type AudioControl,
  type BackendSettings,
  type HealthStatus,
  type RuntimeStatus,
  type ServerEvent,
  type TargetLanguage,
  type TranscriptBlock,
  type ThemeMode,
  type TimingInfo
} from 'src/types/interpreter';

export interface InterpreterState {
  /** Kanonische Backend-Einstellungen ohne lokale Verbindungsdaten. */
  settings: AppSettings;
  /** Nur für HTTP/WebSocket im Frontend; wird nie an PUT/start gesendet. */
  backendUrl: string;
  health: HealthStatus;
  status: RuntimeStatus;
  backendStatus: string;
  serverState: string;
  socketConnected: boolean;
  originalText: string;
  translation: string;
  transcript: TranscriptBlock[];
  liveText: string;
  sourceLang: string;
  targetLang: string;
  engine: string;
  error: string;
  isTranslating: boolean;
  isLoadingSettings: boolean;
  isSavingSettings: boolean;
}

const BACKEND_URL_STORAGE_KEY = 'live-dolmetscher.backend-url';
const UI_PREFERENCES_STORAGE_KEY = 'live-dolmetscher.ui-preferences';

function readUiPreferences(): Partial<AppSettings> {
  try {
    const raw = window.localStorage.getItem(UI_PREFERENCES_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const result: Partial<AppSettings> = {};
    if (parsed.theme === 'system' || parsed.theme === 'dark' || parsed.theme === 'light') {
      result.theme = parsed.theme as ThemeMode;
    }
    if (typeof parsed.transcript_show_translation === 'boolean') {
      result.transcript_show_translation = parsed.transcript_show_translation;
    }
    for (const key of [
      'transcript_original_color',
      'transcript_translation_color',
      'transcript_background_color'
    ] as const) {
      if (typeof parsed[key] === 'string') result[key] = parsed[key];
    }
    if (typeof parsed.transcript_font_size === 'number' && Number.isFinite(parsed.transcript_font_size)) {
      result.transcript_font_size = Math.min(32, Math.max(12, Math.round(parsed.transcript_font_size)));
    }
    return result;
  } catch {
    return {};
  }
}

function uiPreferencesFromSettings(settings: AppSettings): Partial<AppSettings> {
  return {
    theme: settings.theme,
    transcript_show_translation: settings.transcript_show_translation,
    transcript_original_color: settings.transcript_original_color,
    transcript_translation_color: settings.transcript_translation_color,
    transcript_background_color: settings.transcript_background_color,
    transcript_font_size: settings.transcript_font_size
  };
}

function saveUiPreferences(settings: AppSettings): void {
  try {
    window.localStorage.setItem(UI_PREFERENCES_STORAGE_KEY, JSON.stringify(uiPreferencesFromSettings(settings)));
  } catch {
    // The preferences still apply for this session when storage is unavailable.
  }
}

function initialBackendUrl(): string {
  const configured = import.meta.env.VITE_API_URL?.trim();
  if (configured) {
    return configured;
  }
  try {
    const stored = window.localStorage.getItem(BACKEND_URL_STORAGE_KEY);
    if (stored) {
      return stored;
    }
  } catch {
    // Local Storage kann in privaten Browserkontexten gesperrt sein.
  }
  return DEFAULT_BACKEND_URL;
}

function normalizedBackendUrl(value: string): string {
  const backendUrl = value.trim().replace(/\/+$/, '');
  const parsed = new URL(backendUrl);
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Die Backend-URL muss mit http:// oder https:// beginnen.');
  }
  return backendUrl;
}

export const state = reactive<InterpreterState>({
  settings: { ...DEFAULT_SETTINGS, ...readUiPreferences() },
  backendUrl: initialBackendUrl(),
  health: 'unknown',
  status: 'stopped',
  backendStatus: 'Bereit',
  serverState: 'stopped',
  socketConnected: false,
  originalText: '',
  translation: '',
  transcript: [],
  liveText: '',
  sourceLang: '',
  targetLang: '',
  engine: '',
  error: '',
  isTranslating: false,
  isLoadingSettings: false,
  isSavingSettings: false
});

const recorder = new BrowserPcmRecorder();
let socket: WebSocket | null = null;
let connectionPromise: Promise<void> | null = null;
let stopRequested = false;

function setError(message: string): void {
  state.error = message;
}

/** Erstellt ausschließlich kanonische Felder für PUT und WebSocket start. */
function settingsForBackend(settings: AppSettings): BackendSettings {
  const payload: BackendSettings = {
    audio_input: settings.audio_input,
    audio_device: settings.audio_device,
    alsa_device: settings.alsa_device,
    stt_engine: settings.stt_engine,
    model: settings.model,
    openrouter_api_url: settings.openrouter_api_url,
    openrouter_model: settings.openrouter_model,
    compute_device: settings.compute_device,
    compute_type: settings.compute_type,
    language: settings.language_mode === 'auto' ? 'auto' : settings.source_lang,
    language_mode: settings.language_mode,
    silence_duration: settings.silence_duration,
    live_preview: settings.live_preview,
    test_mode: settings.test_mode,
    translation_engine: settings.translation_engine,
    source_lang: settings.language_mode === 'auto' ? 'auto' : settings.source_lang,
    target_lang: settings.target_lang,
    log_path: settings.log_path,
    deepl_api_url: settings.deepl_api_url,
    supertext_api_url: settings.supertext_api_url,
    request_timeout: settings.request_timeout
  };
  // Leere Passwortfelder werden weggelassen und vom Backend behalten.
  if (settings.deepl_api_key.trim()) {
    payload.deepl_api_key = settings.deepl_api_key.trim();
  }
  if (settings.supertext_api_key.trim()) {
    payload.supertext_api_key = settings.supertext_api_key.trim();
  }
  if (settings.openrouter_api_key.trim()) {
    payload.openrouter_api_key = settings.openrouter_api_key.trim();
  }
  return payload;
}

function languageSettingsForBackend(settings: AppSettings): Partial<BackendSettings> {
  return {
    language_mode: settings.language_mode,
    language: settings.language_mode === 'auto' ? 'auto' : settings.source_lang,
    source_lang: settings.language_mode === 'auto' ? 'auto' : settings.source_lang,
    target_lang: settings.target_lang
  };
}

function sendRuntimeLanguage(settings: AppSettings): void {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  try {
    sendControl({ type: 'settings', settings: languageSettingsForBackend(settings) });
  } catch (error) {
    setError(`Richtung konnte nicht aktualisiert werden: ${errorMessage(error)}`);
  }
}

function restartAudioForLanguage(settings: AppSettings): void {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  try {
    sendControl({
      type: 'start',
      audio: settings.audio_input === 'stream' ? 'stream' : 'native',
      settings: settingsForBackend(settings),
      persist_settings: false
    });
  } catch (error) {
    setError(`Audio-Richtung konnte nicht aktualisiert werden: ${errorMessage(error)}`);
  }
}

function setTargetLanguage(target: TargetLanguage): void {
  if (state.settings.language_mode !== 'auto' || !target) return;
  const next = { ...state.settings, target_lang: target };
  state.settings = next;
  sendRuntimeLanguage(next);
}

function toggleDirection(): void {
  if (state.settings.language_mode !== 'manual') return;
  const source = state.settings.source_lang;
  const target = state.settings.target_lang;
  if (!source || source === 'auto' || !target || source === target) return;
  const next = {
    ...state.settings,
    language: target,
    source_lang: target,
    target_lang: source
  };
  state.settings = next;
  if (state.status === 'running') {
    // The STT language is fixed in the recorder.  Restart it so German and
    // French audio cannot continue to be transcribed with the old language.
    restartAudioForLanguage(next);
  } else {
    sendRuntimeLanguage(next);
  }
}

let nextTranscriptId = 1;

function addTranscriptBlock(
  text: string,
  translation: string,
  sourceLang: string,
  targetLang: string,
  engine: string,
  timestamp?: string,
  timing?: TimingInfo
): void {
  if (!text.trim()) return;
  state.transcript.push({
    id: nextTranscriptId++,
    text,
    translation,
    sourceLang,
    targetLang,
    engine,
    timestamp,
    timing
  });
}

function sendControl(control: AudioControl): void {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    throw new Error('Die WebSocket-Verbindung ist nicht geöffnet.');
  }
  socket.send(JSON.stringify(control));
}

function handleServerEvent(raw: unknown): void {
  if (typeof raw !== 'string') {
    setError('Das Backend hat ein ungültiges WebSocket-Ereignis gesendet.');
    return;
  }
  try {
    const event = JSON.parse(raw) as ServerEvent;
    switch (event.type) {
      case 'transcription':
        state.originalText = typeof event.text === 'string' ? event.text : '';
        state.sourceLang = typeof event.source_lang === 'string' ? event.source_lang : '';
        state.targetLang = typeof event.target_lang === 'string' ? event.target_lang : state.settings.target_lang;
        if (state.settings.language_mode === 'auto' && state.targetLang) {
          state.settings.target_lang = state.targetLang as TargetLanguage;
        }
        state.translation = typeof event.translation === 'string' ? event.translation : '';
        state.engine = typeof event.engine === 'string' ? event.engine : '';
        addTranscriptBlock(
          state.originalText,
          state.translation,
          state.sourceLang,
          state.targetLang,
          state.engine,
          event.timestamp,
          event.timing
        );
        state.liveText = '';
        state.error = '';
        break;
      case 'preview':
        state.liveText = typeof event.text === 'string' ? event.text : '';
        break;
      case 'status':
        if (
          typeof event.status === 'string'
          && ['listening', 'recording', 'transcribing', 'inactive', 'stopped', 'running', 'idle'].includes(event.status)
        ) {
          state.serverState = event.status;
        }
        state.backendStatus = event.status === 'settings_updated'
          ? 'Richtung aktualisiert'
          : typeof event.status === 'string' ? event.status : 'Unbekannt';
        if (event.status === 'stopped' && state.status === 'stopping') {
          state.status = 'stopped';
        }
        break;
      case 'error':
        setError(typeof event.message === 'string' ? event.message : 'Backend-Fehler');
        state.status = 'error';
        break;
      default:
        setError('Unbekanntes WebSocket-Ereignis vom Backend.');
    }
  } catch {
    setError('Das Backend hat ein ungültiges JSON-Ereignis gesendet.');
  }
}

function handleSocketClose(closedSocket: WebSocket): void {
  if (socket === closedSocket) {
    socket = null;
    state.socketConnected = false;
  }
  if (!stopRequested && (state.status === 'running' || state.status === 'connecting')) {
    state.status = 'error';
    setError('Die WebSocket-Verbindung wurde beendet.');
  }
}

function connectSocket(): Promise<void> {
  if (socket?.readyState === WebSocket.OPEN) {
    return Promise.resolve();
  }
  if (connectionPromise) {
    return connectionPromise;
  }

  stopRequested = false;
  const promise = new Promise<void>((resolve, reject) => {
    let settled = false;
    let ws: WebSocket;
    try {
      ws = new WebSocket(toWebSocketUrl(state.backendUrl));
    } catch (error) {
      reject(error);
      return;
    }
    socket = ws;

    const timeout = setTimeout(() => {
      if (!settled) {
        settled = true;
        ws.close();
        reject(new Error('Zeitüberschreitung beim Verbinden mit dem WebSocket.'));
      }
    }, 8_000);

    const fail = (message: string): void => {
      if (!settled) {
        settled = true;
        clearTimeout(timeout);
        reject(new Error(message));
      }
    };

    ws.onopen = () => {
      if (settled) {
        return;
      }
      settled = true;
      clearTimeout(timeout);
      state.socketConnected = true;
      state.error = '';
      resolve();
    };
    ws.onmessage = (event) => handleServerEvent(event.data);
    ws.onerror = () => fail('WebSocket-Verbindung konnte nicht hergestellt werden.');
    ws.onclose = () => {
      clearTimeout(timeout);
      fail('WebSocket-Verbindung wurde vor dem Öffnen beendet.');
      handleSocketClose(ws);
    };
  });

  connectionPromise = promise.finally(() => {
    connectionPromise = null;
  });
  return connectionPromise;
}

function rememberBackendUrl(backendUrl: string): void {
  try {
    window.localStorage.setItem(BACKEND_URL_STORAGE_KEY, backendUrl);
  } catch {
    // Die URL bleibt auch ohne Local Storage für diese Sitzung gültig.
  }
}

async function loadSettings(baseUrl = state.backendUrl): Promise<boolean> {
  state.isLoadingSettings = true;
  try {
    const backendUrl = normalizedBackendUrl(baseUrl);
    const loaded = await getSettings(backendUrl);
    state.backendUrl = backendUrl;
    state.settings = {
      ...state.settings,
      ...readUiPreferences(),
      ...loaded,
      // GET liefert absichtlich keine Geheimnisse zurück.
      deepl_api_key: '',
      supertext_api_key: '',
      openrouter_api_key: ''
    };
    rememberBackendUrl(backendUrl);
    state.health = 'online';
    state.error = '';
    return true;
  } catch (error) {
    state.health = 'offline';
    setError(errorMessage(error));
    return false;
  } finally {
    state.isLoadingSettings = false;
  }
}

const AUDIO_RESTART_KEYS = [
  'audio_input',
  'audio_device',
  'alsa_device',
  'stt_engine',
  'model',
  'openrouter_api_url',
  'openrouter_model',
  'openrouter_api_key',
  'compute_device',
  'compute_type',
  'language',
  'language_mode',
  'source_lang',
  'silence_duration',
  'live_preview'
] as const;

function audioSettingsChanged(previous: AppSettings, next: AppSettings): boolean {
  return AUDIO_RESTART_KEYS.some((key) => previous[key] !== next[key]);
}

async function saveSettings(
  settings: AppSettings,
  baseUrl = state.backendUrl
): Promise<boolean> {
  state.isSavingSettings = true;
  const previousSettings = state.settings;
  const uiPreferences = uiPreferencesFromSettings(settings);
  saveUiPreferences(settings);
  state.settings = { ...state.settings, ...uiPreferences };
  try {
    const backendUrl = normalizedBackendUrl(baseUrl);
    const saved = await putSettings(backendUrl, settingsForBackend(settings));
    state.backendUrl = backendUrl;
    state.settings = {
      ...settings,
      ...saved,
      // Nach dem Speichern werden Passwortfelder geleert; configured-Flags
      // zeigen an, ob serverseitig ein Key vorhanden ist.
      deepl_api_key: '',
      supertext_api_key: '',
      openrouter_api_key: '',
      deepl_configured:
        saved.deepl_configured ?? (settings.deepl_api_key.trim() ? true : settings.deepl_configured),
      supertext_configured:
        saved.supertext_configured ??
        (settings.supertext_api_key.trim() ? true : settings.supertext_configured),
      openrouter_configured:
        saved.openrouter_configured ??
        (settings.openrouter_api_key.trim() ? true : settings.openrouter_configured)
    };
    rememberBackendUrl(backendUrl);
    state.error = '';
    if (state.status === 'running' && audioSettingsChanged(previousSettings, settings)) {
      try {
        sendControl({
          type: 'start',
          audio: settings.audio_input === 'stream' ? 'stream' : 'native',
          settings: settingsForBackend(settings)
        });
        state.backendStatus = 'Audio neu gestartet';
      } catch (error) {
        setError(`Audio-Neustart fehlgeschlagen: ${errorMessage(error)}`);
      }
    }
    state.health = 'online';
    return true;
  } catch (error) {
    setError(errorMessage(error));
    return false;
  } finally {
    state.isSavingSettings = false;
  }
}

async function checkHealth(baseUrl = state.backendUrl): Promise<boolean> {
  try {
    await getHealth(normalizedBackendUrl(baseUrl));
    state.health = 'online';
    return true;
  } catch {
    state.health = 'offline';
    return false;
  }
}

async function start(): Promise<boolean> {
  if (state.status === 'running') {
    return true;
  }
  if (state.status === 'connecting') {
    return false;
  }

  state.error = '';
  state.status = 'connecting';
  state.backendStatus = 'Verbinde …';
  stopRequested = false;
  let acceptAudio = false;

  try {
    await connectSocket();
    const audioMode = state.settings.audio_input === 'stream' ? 'stream' : 'native';

    if (audioMode === 'stream') {
      await recorder.start((chunk) => {
        if (acceptAudio && socket?.readyState === WebSocket.OPEN) {
          socket.send(chunk);
        }
      });
      acceptAudio = true;
    }

    // BrowserPcmRecorder liefert bereits 16-kHz-PCM16; sample_rate ist daher
    // weder nötig noch Teil des kanonischen Start-Pakets.
    sendControl({ type: 'start', audio: audioMode, settings: settingsForBackend(state.settings) });
    state.status = 'running';
    state.backendStatus = 'Aktiv';
    return true;
  } catch (error) {
    acceptAudio = false;
    await recorder.stop();
    stopRequested = true;
    if (socket?.readyState === WebSocket.OPEN) {
      try {
        sendControl({ type: 'stop' });
      } catch {
        // Der ursprüngliche Startfehler ist wichtiger als ein Stop-Fehler.
      }
      socket.close(1000, 'Start fehlgeschlagen');
    }
    state.status = 'error';
    state.backendStatus = 'Fehler';
    setError(`Start fehlgeschlagen: ${errorMessage(error)}`);
    return false;
  }
}

function stop(): void {
  stopRequested = true;
  void recorder.stop();
  if (socket?.readyState === WebSocket.OPEN) {
    try {
      sendControl({ type: 'stop' });
    } catch {
      // Das Schließen des Sockets ist auch ohne Stop-Nachricht sicher.
    }
  }
  state.status = 'stopped';
  state.backendStatus = 'Gestoppt';
  state.socketConnected = false;
  socket?.close(1000, 'Gestoppt');
}

async function translateText(text: string): Promise<boolean> {
  if (!text.trim()) {
    setError('Bitte geben Sie zuerst einen Text ein.');
    return false;
  }
  state.isTranslating = true;
  state.error = '';
  try {
    const response = await translate(state.backendUrl, {
      text,
      source_lang: state.settings.source_lang === 'auto' ? undefined : state.settings.source_lang,
      target_lang: state.settings.target_lang
    });
    state.originalText = response.text;
    state.translation = response.translation;
    state.sourceLang = response.source_lang;
    state.targetLang = response.target_lang;
    state.engine = response.engine;
    addTranscriptBlock(
      state.originalText,
      state.translation,
      state.sourceLang,
      state.targetLang,
      state.engine,
      undefined,
      response.timing
    );
    return true;
  } catch (error) {
    setError(`Übersetzung fehlgeschlagen: ${errorMessage(error)}`);
    return false;
  } finally {
    state.isTranslating = false;
  }
}

function setTranscriptFontSize(size: number): void {
  const clamped = Math.min(32, Math.max(12, Math.round(size)));
  state.settings.transcript_font_size = clamped;
  saveUiPreferences(state.settings);
}

function clearTranscript(): void {
  state.transcript = [];
  state.originalText = '';
  state.translation = '';
  state.liveText = '';
  state.sourceLang = '';
  state.targetLang = '';
  state.engine = '';
}

function dispose(): void {
  stop();
}

export function useInterpreterStore() {
  return {
    state,
    loadSettings,
    saveSettings,
    checkHealth,
    start,
    stop,
    translateText,
    clearTranscript,
    setTranscriptFontSize,
    setTargetLanguage,
    toggleDirection,
    dispose
  };
}
