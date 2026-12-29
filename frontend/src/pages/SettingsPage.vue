<template>
  <q-page class="q-pa-md q-pa-lg-md">
    <div class="page-max">
      <div class="row items-start justify-between q-col-gutter-md q-mb-md">
        <div>
          <h1 class="text-h4 text-weight-medium q-my-none">Einstellungen</h1>
          <div class="text-grey-7 q-mt-xs">Audio, Whisper, Übersetzung und Backend verbinden</div>
        </div>
        <q-btn flat no-caps icon="arrow_back" label="Zur Hauptansicht" to="/" class="text-primary" />
      </div>

      <q-banner v-if="state.error" dense class="bg-red-1 text-negative q-mb-md" rounded>
        <template #avatar><q-icon name="error" /></template>
        {{ state.error }}
      </q-banner>

      <q-card flat bordered class="q-pa-md q-mb-md">
        <div class="row items-center q-col-gutter-sm">
          <div class="text-h6 col-12 col-sm-auto">Backend-Verbindung</div>
          <q-space />
          <q-chip
            dense
            :color="state.health === 'online' ? 'positive' : state.health === 'offline' ? 'negative' : 'grey'"
            :text-color="state.health === 'unknown' ? 'black' : 'white'"
            icon="health_and_safety"
          >
            {{ healthLabel }}
          </q-chip>
        </div>
        <div class="text-caption text-grey-7 q-mt-sm">
          Standard: http://127.0.0.1:8000. Alternativ kann VITE_API_URL beim Build gesetzt werden.
        </div>
        <div class="row q-col-gutter-sm q-mt-sm">
          <q-btn outline color="primary" icon="refresh" label="Einstellungen laden" no-caps :loading="state.isLoadingSettings" @click="reload" />
          <q-btn outline color="secondary" icon="health_and_safety" label="Health prüfen" no-caps @click="checkBackend" />
        </div>
      </q-card>

      <q-form @submit="submit">
        <q-card flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-md">Audioeingang</div>
          <q-select
            v-model="form.audio_input"
            :options="audioOptions"
            outlined
            emit-value
            map-options
            label="Quelle"
            class="q-mb-md"
          >
            <template #hint>
              Browser-Mikrofon nur für stream; PyAudio und ALSA werden vom Backend übernommen.
            </template>
          </q-select>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-sm-6">
              <q-input
                v-model="audioDeviceText"
                outlined
                type="number"
                min="0"
                step="1"
                label="Audio-Geräteindex (PyAudio)"
                hint="Leer für null / automatische Auswahl"
              />
            </div>
            <div class="col-12 col-sm-6">
              <q-input v-model="form.alsa_device" outlined label="ALSA-Gerät" hint="Zum Beispiel pulse oder plughw:0,0" />
            </div>
          </div>
          <q-select
            v-model="form.stt_engine"
            :options="sttEngineOptions"
            outlined
            emit-value
            map-options
            label="Transkriptions-Engine"
            class="q-mt-md"
          />
          <q-select
            v-model="form.model"
            :options="modelOptions"
            outlined
            use-input
            fill-input
            hide-selected
            input-debounce="0"
            new-value-mode="add-unique"
            emit-value
            map-options
            label="Lokales STT-Modell / Modellpfad"
            hint="Zum Beispiel small, large-v3 oder ein von RealtimeSTT unterstützter Modellpfad"
            class="q-mt-md q-mb-md"
          />
          <div class="row q-col-gutter-md">
            <div class="col-12 col-sm-6">
              <q-select
                v-model="form.compute_device"
                :options="computeDeviceOptions"
                outlined
                emit-value
                map-options
                label="Compute-Device"
              />
            </div>
            <div class="col-12 col-sm-6">
              <q-select
                v-model="form.compute_type"
                :options="computeTypeOptions"
                outlined
                emit-value
                map-options
                label="Compute-Type"
              />
            </div>
          </div>
        </q-card>

        <q-card v-if="form.stt_engine === 'openrouter'" flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-sm">OpenRouter Speech-to-Text</div>
          <div class="text-caption text-grey-7 q-mb-md">
            Audio wird vom Backend an OpenRouter gesendet. Die finale Transkription ist cloudbasiert;
            Live-Preview wird für diese Engine deaktiviert. Es können Kosten anfallen.
          </div>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-6">
              <q-input v-model="form.openrouter_api_url" outlined label="OpenRouter-API-Basis-URL" hint="Zum Beispiel https://openrouter.ai/api/v1" />
            </div>
            <div class="col-12 col-md-6">
              <q-select
                v-model="form.openrouter_model"
                :options="openRouterModelOptions"
                outlined
                use-input
                fill-input
                hide-selected
                input-debounce="0"
                new-value-mode="add-unique"
                emit-value
                map-options
                label="OpenRouter-STT-Modell"
                hint="Modell-ID oder beliebige Test-ID eingeben"
              />
            </div>
          </div>
          <q-input
            v-model="form.openrouter_api_key"
            outlined
            type="password"
            label="OpenRouter-API-Key"
            autocomplete="new-password"
            hint="Leer lassen, um einen bereits gespeicherten Key zu behalten. GET liefert keine Keys."
            class="q-mt-md"
          />
          <div class="row q-col-gutter-sm items-center q-mt-sm">
            <q-chip dense :color="form.openrouter_configured ? 'positive' : 'grey'" text-color="white">
              OpenRouter: {{ form.openrouter_configured ? 'Key vorhanden' : 'Kein Key konfiguriert' }}
            </q-chip>
            <q-btn
              flat
              dense
              no-caps
              icon="cloud_download"
              label="OpenRouter-Modelle laden"
              :loading="openRouterModelsLoading"
              @click="loadOpenRouterModels"
            />
          </div>
          <div class="text-caption text-grey-7 q-mt-xs">
            Bei einem neu eingegebenen Key zuerst speichern, damit die Modellabfrage ihn verwendet.
          </div>
        </q-card>

        <q-card flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-md">Transkription</div>
          <q-select
            v-model="form.language_mode"
            :options="languageModeOptions"
            outlined
            emit-value
            map-options
            label="Sprachmodus"
            class="q-mb-md"
          />
          <div class="row q-col-gutter-md">
            <div v-if="form.language_mode === 'manual'" class="col-12 col-sm-4">
              <q-select
                v-model="form.source_lang"
                :options="languageOptions"
                outlined
                emit-value
                map-options
                label="Quell- / Transkriptionssprache"
                @update:model-value="syncSourceLanguage"
              />
            </div>
            <div class="col-12 col-sm-4">
              <q-select
                v-model="form.target_lang"
                :options="targetLanguageOptions"
                outlined
                emit-value
                map-options
                label="Zielsprache"
              />
            </div>
          </div>
          <div class="text-caption text-grey-7 q-mt-xs">
            {{ form.language_mode === 'auto'
              ? 'Automatische Spracherkennung; die Zielsprache kann im Gesprächsverlauf geändert werden.'
              : 'Quell- und Transkriptionssprache sind identisch. Die Richtung kann im Verlauf getauscht werden.' }}
          </div>
          <q-input
            v-model.number="form.silence_duration"
            outlined
            type="number"
            min="0.01"
            step="0.1"
            label="Pausendauer / Silence Duration (Sekunden)"
            class="q-mt-md"
            :rules="[positiveNumber]"
          />
          <q-toggle v-model="form.live_preview" label="Live-Preview anzeigen" color="primary" class="q-mt-md" />
          <q-toggle
            v-model="form.test_mode"
            label="Test-Modus: Latenzen messen und in SQLite speichern"
            color="primary"
            class="q-mt-md"
          />
          <div class="text-caption text-grey-7 q-mt-xs">
            Messwerte werden pro Satz gespeichert und über GET /api/test-measurements abrufbar.
          </div>
          <q-btn
            flat
            dense
            no-caps
            icon="query_stats"
            label="Testergebnisse ansehen"
            to="/test-results"
            class="q-mt-xs"
          />
        </q-card>

        <q-card flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-md">Darstellung</div>
          <q-select
            v-model="form.theme"
            :options="themeOptions"
            outlined
            emit-value
            map-options
            label="Theme"
            class="q-mb-md"
          />
          <q-toggle
            v-model="form.transcript_show_translation"
            label="Übersetzung im Scrollverlauf anzeigen (aus = nur Transkript)"
            color="primary"
            class="q-mb-md"
          />
          <ColorField
            v-model="form.transcript_original_color"
            label="Originaltext-Farbe"
            fallback="#263238"
          />
          <ColorField
            v-model="form.transcript_translation_color"
            label="Übersetzungs-Farbe"
            fallback="#1565c0"
          />
          <ColorField
            v-model="form.transcript_background_color"
            label="Hintergrund-Farbe des Scrollverlaufs"
            fallback="#ffffff"
          />
        </q-card>

        <q-card flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-md">Übersetzungsengine</div>
          <q-select
            v-model="form.translation_engine"
            :options="engineOptions"
            outlined
            emit-value
            map-options
            label="Engine"
            hint="none deaktiviert die Übersetzung"
            class="q-mb-md"
          />
          <div class="row q-col-gutter-md">
            <div class="col-12 col-sm-6">
              <q-input v-model="form.deepl_api_url" outlined label="DeepL-API-URL" />
            </div>
            <div class="col-12 col-sm-6">
              <q-input v-model="form.supertext_api_url" outlined label="Supertext-API-URL" />
            </div>
          </div>
          <div class="row q-col-gutter-md q-mt-md">
            <div class="col-12 col-sm-6">
              <q-input
                v-model.number="form.request_timeout"
                outlined
                type="number"
                min="0.1"
                step="0.1"
                label="Request-Timeout (Sekunden)"
                :rules="[positiveNumber]"
              />
            </div>
            <div class="col-12 col-sm-6">
              <q-input v-model="form.log_path" outlined label="Protokollpfad" hint="Relativ zum Backend-Arbeitsverzeichnis" />
            </div>
          </div>
          <div class="row q-col-gutter-sm q-mt-md q-mb-sm">
            <q-chip dense :color="form.deepl_configured ? 'positive' : 'grey'" text-color="white">
              DeepL: {{ form.deepl_configured ? 'Key vorhanden' : 'Kein Key konfiguriert' }}
            </q-chip>
            <q-chip dense :color="form.supertext_configured ? 'positive' : 'grey'" text-color="white">
              Supertext: {{ form.supertext_configured ? 'Key vorhanden' : 'Kein Key konfiguriert' }}
            </q-chip>
          </div>
          <q-input
            v-model="form.deepl_api_key"
            outlined
            type="password"
            label="DeepL-API-Key"
            autocomplete="new-password"
            hint="Optional; leer lassen, um einen bereits gespeicherten Key zu behalten. GET liefert keine Keys."
            class="q-mb-md"
          />
          <q-input
            v-model="form.supertext_api_key"
            outlined
            type="password"
            label="Supertext-API-Key"
            autocomplete="new-password"
            hint="Optional; nur für die Engine supertext erforderlich."
          />
        </q-card>

        <q-card flat bordered class="q-pa-md q-mb-md">
          <div class="text-h6 q-mb-md">Backend-URL (nur Frontend)</div>
          <q-input
            v-model="backendUrl"
            outlined
            label="Backend-URL"
            placeholder="http://127.0.0.1:8000"
            :rules="[isBackendUrl, (value) => value.length > 0 || 'Backend-URL ist erforderlich.']"
          >
            <template #append><q-icon name="dns" /></template>
          </q-input>
          <div class="text-caption text-grey-7 q-mt-sm">
            Diese URL wird lokal im Browser gespeichert und weder per PUT noch per WebSocket-start an das Backend gesendet.
          </div>
        </q-card>

        <div class="row q-col-gutter-sm q-mb-lg">
          <q-btn type="submit" color="primary" icon="save" label="Einstellungen speichern" no-caps :loading="state.isSavingSettings" />
          <q-btn flat color="grey-8" icon="restart_alt" label="Verwerfen" no-caps :disable="state.isSavingSettings" @click="resetForm" />
        </div>
      </q-form>

      <q-dialog v-model="showUnsavedDialog" persistent>
        <q-card>
          <q-card-section class="text-h6">Sollen die Einstellungen gespeichert werden?</q-card-section>
          <q-card-section v-if="state.error" class="text-negative">{{ state.error }}</q-card-section>
          <q-card-actions align="right">
            <q-btn flat no-caps label="Nein" @click="discardAndLeave" />
            <q-btn
              color="primary"
              no-caps
              label="Ja"
              :loading="state.isSavingSettings"
              @click="saveAndLeave"
            />
          </q-card-actions>
        </q-card>
      </q-dialog>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { onBeforeRouteLeave } from 'vue-router';
import { Notify } from 'quasar';
import { errorMessage, getOpenRouterModels } from 'src/services/api';
import { useInterpreterStore } from 'src/stores/interpreter';
import ColorField from 'src/components/ColorField.vue';
import {
  COMPUTE_DEVICES,
  COMPUTE_TYPES,
  LANGUAGE_CODES,
  LANGUAGE_NAMES,
  TARGET_LANGUAGES,
  WHISPER_MODELS,
  type AppSettings,
  type OpenRouterModel,
  type TargetLanguage
} from 'src/types/interpreter';

const { state, loadSettings, saveSettings, checkHealth } = useInterpreterStore();
const form = ref<AppSettings>({ ...state.settings });
const backendUrl = ref(state.backendUrl);
const audioDeviceText = ref(audioDeviceToText(state.settings.audio_device));
const savedSnapshot = ref('');
const showUnsavedDialog = ref(false);
const openRouterModels = ref<OpenRouterModel[]>([]);
const openRouterModelsLoading = ref(false);
let pendingNavigation: (() => void) | null = null;

function snapshotSettings(settings: AppSettings, audioDevice: string, backend: string): string {
  return JSON.stringify({ settings, audioDevice, backendUrl: backend });
}

savedSnapshot.value = snapshotSettings(
  state.settings,
  audioDeviceToText(state.settings.audio_device),
  state.backendUrl
);

const isDirty = computed(() => {
  return snapshotSettings(form.value, audioDeviceText.value, backendUrl.value) !== savedSnapshot.value;
});

const audioOptions = [
  { label: 'Browser-Mikrofon (stream)', value: 'stream' },
  { label: 'PyAudio (Backend)', value: 'pyaudio' },
  { label: 'ALSA (Backend)', value: 'alsa' }
];
const sttEngineOptions = [
  { label: 'Lokal (RealtimeSTT)', value: 'local' },
  { label: 'OpenRouter STT', value: 'openrouter' }
];
function modelOptionsFor(values: string[]): Array<{ label: string; value: string }> {
  return [...new Set(values.filter((value) => value.trim()))].map((value) => ({ label: value, value }));
}
const modelOptions = computed(() => modelOptionsFor([...WHISPER_MODELS, form.value.model]));
const openRouterModelOptions = computed(() => {
  const sortedModels = [...openRouterModels.value]
    .sort((left, right) => left.id.localeCompare(right.id, 'de', { sensitivity: 'base', numeric: true }))
    .map((model) => model.id);
  return modelOptionsFor([...sortedModels, form.value.openrouter_model]);
});
const computeDeviceOptions = COMPUTE_DEVICES.map((value) => ({
  label: value === 'cpu' ? 'CPU' : 'CUDA (GPU)',
  value
}));
const computeTypeOptions = COMPUTE_TYPES.map((value) => ({ label: value, value }));
const languageOptions = LANGUAGE_CODES.map((value) => ({
  label: LANGUAGE_NAMES[value],
  value
}));
const targetLanguageOptions = TARGET_LANGUAGES.map((value) => ({
  label: LANGUAGE_NAMES[value],
  value
}));
const languageModeOptions = [
  { label: 'Automatische Spracherkennung', value: 'auto' },
  { label: 'Manuelle Sprachpaare', value: 'manual' }
];
const engineOptions = [
  { label: 'Keine Übersetzung', value: 'none' },
  { label: 'Argos Translate', value: 'argos' },
  { label: 'Opus MT', value: 'opus-mt' },
  { label: 'DeepL', value: 'deepl' },
  { label: 'Supertext', value: 'supertext' }
];
const themeOptions = [
  { label: 'System', value: 'system' },
  { label: 'Dunkel', value: 'dark' },
  { label: 'Hell', value: 'light' }
];

const healthLabel = computed(() => {
  if (state.health === 'online') return 'Online';
  if (state.health === 'offline') return 'Offline';
  return 'Nicht geprüft';
});

function audioDeviceToText(value: number | null): string {
  return value === null ? '' : String(value);
}

function syncSourceLanguage(value: TargetLanguage | null): void {
  if (!value) return;
  form.value.source_lang = value;
  form.value.language = value;
}

function syncSettings(settings: AppSettings): void {
  form.value = { ...settings };
  if (form.value.language_mode === 'auto') {
    form.value.language = 'auto';
    form.value.source_lang = 'auto';
  } else {
    if (form.value.source_lang === 'auto') {
      form.value.source_lang = form.value.language !== 'auto' ? form.value.language : 'de';
    }
    form.value.language = form.value.source_lang;
  }
  audioDeviceText.value = audioDeviceToText(settings.audio_device);
}

function markSaved(): void {
  syncSettings(state.settings);
  backendUrl.value = state.backendUrl;
  savedSnapshot.value = snapshotSettings(
    state.settings,
    audioDeviceToText(state.settings.audio_device),
    state.backendUrl
  );
}

function audioDeviceValue(): number | null | undefined {
  const raw = audioDeviceText.value.trim();
  if (raw === '') return null;
  const value = Number(raw);
  if (!Number.isInteger(value) || value < 0) {
    Notify.create({
      type: 'warning',
      message: 'Audio-Geräteindex muss eine nicht negative ganze Zahl oder leer sein.',
      timeout: 4000
    });
    return undefined;
  }
  return value;
}

watch(
  () => state.settings,
  (settings) => {
    if (!state.isSavingSettings && !isDirty.value) syncSettings(settings);
  },
  { deep: true }
);
watch(
  () => form.value.language_mode,
  (mode) => {
    if (mode === 'auto') {
      form.value.language = 'auto';
      form.value.source_lang = 'auto';
    } else if (form.value.source_lang === 'auto') {
      const fallback = form.value.language !== 'auto' ? form.value.language : 'de';
      form.value.source_lang = fallback;
      form.value.language = fallback;
    }
  }
);

watch(
  () => state.backendUrl,
  (value) => {
    if (!isDirty.value) {
      backendUrl.value = value;
      savedSnapshot.value = snapshotSettings(
        state.settings,
        audioDeviceToText(state.settings.audio_device),
        value
      );
    }
  }
);

onBeforeRouteLeave((to, from, next) => {
  if (!isDirty.value) {
    next();
    return;
  }
  pendingNavigation = () => next();
  showUnsavedDialog.value = true;
});

async function loadOpenRouterModels(): Promise<void> {
  openRouterModelsLoading.value = true;
  try {
    openRouterModels.value = await getOpenRouterModels(backendUrl.value);
    Notify.create({ type: 'positive', message: `${openRouterModels.value.length} OpenRouter-STT-Modelle geladen.`, timeout: 2500 });
  } catch (error) {
    Notify.create({ type: 'negative', message: errorMessage(error), timeout: 6000 });
  } finally {
    openRouterModelsLoading.value = false;
  }
}

onMounted(async () => {
  const loaded = await loadSettings();
  markSaved();
  await checkHealth();
  if (loaded && state.settings.openrouter_configured) {
    await loadOpenRouterModels();
  }
  if (!loaded) {
    Notify.create({ type: 'warning', message: 'Einstellungen konnten nicht geladen werden.', timeout: 4000 });
  }
});

async function submit(): Promise<void> {
  const audioDevice = audioDeviceValue();
  if (audioDevice === undefined) return;
  const success = await saveSettings({ ...form.value, audio_device: audioDevice }, backendUrl.value);
  if (success) {
    markSaved();
  }
  Notify.create({
    type: success ? 'positive' : 'negative',
    message: success ? 'Einstellungen gespeichert.' : state.error || 'Speichern fehlgeschlagen.',
    timeout: success ? 2500 : 6000
  });
}

async function saveAndLeave(): Promise<void> {
  const audioDevice = audioDeviceValue();
  if (audioDevice === undefined) return;
  const success = await saveSettings({ ...form.value, audio_device: audioDevice }, backendUrl.value);
  if (!success) return;
  markSaved();
  showUnsavedDialog.value = false;
  const navigation = pendingNavigation;
  pendingNavigation = null;
  navigation?.();
}

function discardAndLeave(): void {
  markSaved();
  state.error = '';
  showUnsavedDialog.value = false;
  const navigation = pendingNavigation;
  pendingNavigation = null;
  navigation?.();
}

async function reload(): Promise<void> {
  const success = await loadSettings(backendUrl.value);
  markSaved();
  await checkHealth(backendUrl.value);
  Notify.create({
    type: success ? 'positive' : 'negative',
    message: success ? 'Einstellungen geladen.' : state.error || 'Laden fehlgeschlagen.',
    timeout: success ? 2000 : 5000
  });
}

async function checkBackend(): Promise<void> {
  const online = await checkHealth(backendUrl.value);
  Notify.create({
    type: online ? 'positive' : 'negative',
    message: online ? 'Backend ist erreichbar.' : 'Backend ist nicht erreichbar.',
    timeout: 3000
  });
}

function positiveNumber(value: unknown): boolean | string {
  return (value !== null && value !== '' && Number(value) > 0) || 'Bitte eine Zahl größer als null eingeben.';
}

function isBackendUrl(value: unknown): boolean | string {
  return (
    (typeof value === 'string' && /^https?:\/\//.test(value)) ||
    'Bitte http:// oder https:// verwenden.'
  );
}

function resetForm(): void {
  markSaved();
  state.error = '';
}
</script>
