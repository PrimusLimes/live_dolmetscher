<template>
  <q-page class="q-pa-md q-pa-lg-md">
    <div class="page-max">
      <div class="row items-start justify-between q-col-gutter-md q-mb-md">
        <div>
          <h1 class="text-h4 text-weight-medium q-my-none">Live-Dolmetscher</h1>
          <div class="text-grey-7 q-mt-xs">
            Transkription und Übersetzung in Echtzeit
          </div>
        </div>
      </div>

      <q-banner v-if="state.error" dense class="bg-red-1 text-negative q-mb-md" rounded>
        <template #avatar>
          <q-icon name="error" />
        </template>
        {{ state.error }}
        <template #action>
          <q-btn flat dense icon="close" aria-label="Fehlermeldung schließen" @click="state.error = ''" />
        </template>
      </q-banner>

      <q-card flat bordered class="q-pa-md q-mb-md">
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-8">
        <div class="row items-center q-col-gutter-sm">
          <q-chip :color="statusColor" text-color="white" icon="sync">{{ statusLabel }}</q-chip>
          <q-chip outline color="primary" icon="dns">{{ state.backendStatus }}</q-chip>
          <q-chip
            :color="state.health === 'online' ? 'positive' : state.health === 'offline' ? 'negative' : 'grey'"
            :text-color="state.health === 'unknown' ? 'black' : 'white'"
            icon="health_and_safety"
          >
            {{ healthLabel }}
          </q-chip>
        </div>
        <div class="text-caption text-grey-7 q-mt-sm text-break">
          Backend: {{ state.backendUrl }}
        </div>
        <div class="text-body2 q-mt-sm">
          Sprache: <strong>{{ sourceLabel }}</strong>
          <q-icon name="arrow_forward" class="q-mx-xs" />
          <strong>{{ targetLabel }}</strong>
          <span v-if="state.engine" class="text-grey-7"> · Engine: {{ state.engine }}</span>
          <span v-if="state.settings.test_mode" class="text-warning"> · Test-Modus</span>
        </div>
        <div class="row q-col-gutter-sm q-mt-md">
          <q-btn
            color="primary"
            icon="play_arrow"
            label="Start"
            no-caps
            :loading="state.status === 'connecting'"
            :disable="state.status === 'running'"
            @click="handleStart"
          />
          <q-btn
            color="negative"
            icon="stop"
            label="Stopp"
            no-caps
            outline
            :disable="state.status === 'stopped' || state.status === 'stopping'"
            @click="handleStop"
          />
        </div>
        <div class="text-caption text-grey-7 q-mt-sm">
          Audioeingang: {{ audioInputLabel }}<span v-if="state.settings.live_preview"> · Live-Preview aktiv</span>
        </div>
          </div>
          <div class="col-12 col-md-4">
            <div class="q-mb-sm">
              <div class="text-caption text-grey-7">Transkriptions-Engine</div>
              <div class="text-body2">
                <strong>{{ transcriptionEngineLabel }}</strong>
                <div class="text-break">{{ transcriptionModel }}</div>
              </div>
            </div>
            <div class="q-mb-sm">
              <div class="text-caption text-grey-7">Sprachmodus</div>
              <div class="text-body2">{{ languageModeLabel }}</div>
            </div>
            <div>
              <div class="text-caption text-grey-7">Übersetzungsengine</div>
              <div class="text-body2">{{ translationEngineLabel }}</div>
            </div>
          </div>
        </div>
      </q-card>

      <q-banner v-if="state.settings.live_preview" dense class="bg-blue-1 text-blue-10 q-mb-md" rounded>
        <strong>Live-Preview:</strong>
        <span class="q-ml-xs">{{ state.liveText || 'Noch keine Transkription eingegangen.' }}</span>
      </q-banner>

      <div
        ref="transcriptFullscreenElement"
        class="transcript-fullscreen-container"
        :class="{ 'transcript-fullscreen-active': isTranscriptFullscreen }"
      >
      <q-card flat bordered class="q-pa-md q-mb-md transcript-card">
        <div class="row transcript-toolbar q-mb-sm">
          <div class="transcript-title">
            <div class="text-h6">Gesprächsverlauf</div>
            <div class="text-caption text-grey-7">Neue Blöcke werden wie in einem Terminal angehängt.</div>
          </div>
          <div class="row items-center justify-center q-col-gutter-xs transcript-toolbar-center">
            <q-chip dense outline color="primary" icon="graphic_eq">
              Server: {{ state.serverState }}
            </q-chip>
            <q-select
              v-if="state.settings.language_mode === 'auto'"
              :model-value="state.settings.target_lang"
              :options="targetLanguageOptions"
              outlined
              dense
              emit-value
              map-options
              label="Zielsprache"
              style="min-width: 180px"
              @update:model-value="changeTargetLanguage"
            />
            <q-btn
              v-else
              flat
              dense
              no-caps
              icon="swap_horiz"
              label="Richtung tauschen"
              @click="toggleDirection"
            />
          </div>
          <div class="row q-col-gutter-xs items-center transcript-toolbar-actions">
            <q-btn
              flat
              dense
              round
              label="−"
              title="Text verkleinern"
              aria-label="Text verkleinern"
              :disable="state.settings.transcript_font_size <= 12"
              @click="changeFontSize(-1)"
            />
            <q-btn
              flat
              dense
              round
              label="+"
              title="Text vergrößern"
              aria-label="Text vergrößern"
              :disable="state.settings.transcript_font_size >= 32"
              @click="changeFontSize(1)"
            />
            <q-btn
              flat
              dense
              round
              :icon="isTranscriptFullscreen ? 'fullscreen_exit' : 'fullscreen'"
              :title="isTranscriptFullscreen ? 'Fullscreen beenden' : 'Transkript im Fullscreen anzeigen'"
              aria-label="Transkript-Fullscreen umschalten"
              @click="toggleTranscriptFullscreen"
            />
            <q-btn flat dense no-caps icon="vertical_align_bottom" label="Neueste" @click="scrollToLatest" />
            <q-btn flat dense no-caps icon="delete_sweep" label="Verlauf leeren" @click="clearHistory" />
          </div>
        </div>
        <div
          ref="transcriptElement"
          class="transcript-scroll text-preserve"
          :style="[transcriptBackgroundStyle, transcriptFontStyle]"
          @scroll="onTranscriptScroll"
        >
          <div v-if="state.transcript.length === 0" class="text-grey-7 q-pa-md">
            Noch keine Transkription eingegangen.
          </div>
          <article v-for="block in state.transcript" :key="block.id" class="transcript-block">
            <div class="transcript-original" :style="transcriptOriginalStyle">{{ block.text }}</div>
            <div
              v-if="state.settings.transcript_show_translation && block.translation"
              class="transcript-translation"
              :style="transcriptTranslationStyle"
            >{{ block.translation }}</div>
            <div v-if="state.settings.test_mode && block.timing" class="transcript-timing">
              Recording → Text: {{ formatDuration(block.timing.transcription_duration_ms) }} ·
              Text → Übersetzung: {{ formatDuration(block.timing.translation_duration_ms) }} ·
              Gesamt: {{ formatDuration(block.timing.total_duration_ms) }}
            </div>
          </article>
        </div>
      </q-card>
      </div>

      <q-card v-if="state.settings.transcript_show_translation" flat bordered class="q-pa-md q-mt-md">
        <q-card-section class="q-pa-none q-mb-md">
          <div class="text-h6">Manuelle Textübersetzung</div>
          <div class="text-caption text-grey-7">
            Text über HTTP an <code>POST /api/translate</code> senden.
          </div>
        </q-card-section>
        <q-input
          v-model="manualText"
          outlined
          type="textarea"
          rows="4"
          label="Text zum Übersetzen"
          placeholder="Zum Beispiel: Guten Tag, wie geht es Ihnen?"
          @keyup.ctrl.enter="translateManual"
        >
          <template #after>
            <q-btn
              flat
              round
              icon="content_paste_go"
              title="Originaltext übernehmen"
              aria-label="Originaltext übernehmen"
              @click="useOriginalText"
            />
          </template>
        </q-input>
        <div class="row items-center q-col-gutter-sm q-mt-md">
          <q-btn
            color="secondary"
            icon="translate"
            label="Text übersetzen"
            no-caps
            :loading="state.isTranslating"
            @click="translateManual"
          />
          <span class="text-caption text-grey-7">Tastenkürzel: Strg + Enter</span>
        </div>
      </q-card>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { Notify } from 'quasar';
import { useInterpreterStore } from 'src/stores/interpreter';
import { LANGUAGE_NAMES, TARGET_LANGUAGES, type TargetLanguage } from 'src/types/interpreter';

const {
  state,
  start,
  stop,
  translateText,
  checkHealth,
  clearTranscript,
  setTranscriptFontSize,
  setTargetLanguage,
  toggleDirection
} = useInterpreterStore();
const manualText = ref('');
const transcriptElement = ref<HTMLElement | null>(null);
const transcriptFullscreenElement = ref<HTMLElement | null>(null);
const autoScroll = ref(true);
const isTranscriptFullscreen = ref(false);
const targetLanguageOptions = TARGET_LANGUAGES.map((value) => ({
  label: LANGUAGE_NAMES[value],
  value
}));
const targetLabel = computed(() => state.settings.target_lang);
const transcriptionEngineLabel = computed(() =>
  state.settings.stt_engine === 'openrouter' ? 'OpenRouter STT' : 'Lokal (RealtimeSTT)'
);
const transcriptionModel = computed(() =>
  state.settings.stt_engine === 'openrouter'
    ? state.settings.openrouter_model
    : state.settings.model
);
const languageModeLabel = computed(() =>
  state.settings.language_mode === 'auto' ? 'Automatische Spracherkennung' : 'Manuelle Sprachpaare'
);
const translationEngineLabels: Record<string, string> = {
  none: 'Keine Übersetzung',
  argos: 'Argos Translate',
  'opus-mt': 'OPUS-MT',
  deepl: 'DeepL',
  supertext: 'Supertext'
};
const translationEngineLabel = computed(() =>
  translationEngineLabels[state.settings.translation_engine] ?? state.settings.translation_engine
);

function changeTargetLanguage(value: TargetLanguage | null): void {
  if (value) setTargetLanguage(value);
}

const transcriptFontStyle = computed(() => ({
  fontSize: `${state.settings.transcript_font_size}px`
}));

function changeFontSize(delta: number): void {
  setTranscriptFontSize(state.settings.transcript_font_size + delta);
}

async function toggleTranscriptFullscreen(): Promise<void> {
  const element = transcriptFullscreenElement.value;
  if (!element) return;
  if (document.fullscreenElement) {
    try {
      await document.exitFullscreen();
    } catch {
      // The CSS fallback can still be closed with the same button.
    }
    isTranscriptFullscreen.value = false;
    return;
  }
  if (element.requestFullscreen) {
    try {
      await element.requestFullscreen();
      isTranscriptFullscreen.value = true;
      return;
    } catch {
      // Fall back to the fixed-position fullscreen mode below.
    }
  }
  isTranscriptFullscreen.value = !isTranscriptFullscreen.value;
}

function onFullscreenChange(): void {
  isTranscriptFullscreen.value = document.fullscreenElement === transcriptFullscreenElement.value;
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && isTranscriptFullscreen.value && !document.fullscreenElement) {
    isTranscriptFullscreen.value = false;
  }
}

onMounted(() => {
  document.addEventListener('fullscreenchange', onFullscreenChange);
  document.addEventListener('keydown', onKeydown);
});

onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', onFullscreenChange);
  document.removeEventListener('keydown', onKeydown);
});

const transcriptOriginalStyle = computed(() =>
  state.settings.transcript_original_color ? { color: state.settings.transcript_original_color } : {}
);
const transcriptTranslationStyle = computed(() =>
  state.settings.transcript_translation_color ? { color: state.settings.transcript_translation_color } : {}
);
const transcriptBackgroundStyle = computed(() =>
  state.settings.transcript_background_color
    ? { backgroundColor: state.settings.transcript_background_color }
    : {}
);

function formatDuration(value: number | null | undefined): string {
  return value == null ? 'unbekannt' : `${value.toFixed(0)} ms`;
}

async function scrollToLatest(): Promise<void> {
  autoScroll.value = true;
  await nextTick();
  if (transcriptElement.value) {
    transcriptElement.value.scrollTop = transcriptElement.value.scrollHeight;
  }
}

function onTranscriptScroll(): void {
  const element = transcriptElement.value;
  if (!element) return;
  autoScroll.value = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
}

function clearHistory(): void {
  clearTranscript();
  autoScroll.value = true;
  void nextTick(() => {
    if (transcriptElement.value) transcriptElement.value.scrollTop = 0;
  });
}

watch(
  () => state.transcript.length,
  async () => {
    if (!autoScroll.value) return;
    await nextTick();
    if (transcriptElement.value) {
      transcriptElement.value.scrollTop = transcriptElement.value.scrollHeight;
    }
  }
);

const statusLabel = computed(() => {
  const labels = {
    stopped: 'Gestoppt',
    connecting: 'Verbinde …',
    running: 'Live läuft',
    stopping: 'Wird gestoppt …',
    error: 'Fehler'
  };
  return labels[state.status];
});

const statusColor = computed(() => {
  if (state.status === 'running') return 'positive';
  if (state.status === 'error') return 'negative';
  if (state.status === 'connecting' || state.status === 'stopping') return 'warning';
  return 'grey-7';
});

const healthLabel = computed(() => {
  if (state.health === 'online') return 'Backend online';
  if (state.health === 'offline') return 'Backend offline';
  return 'Backend nicht geprüft';
});

const sourceLabel = computed(() => {
  if (state.settings.language_mode === 'manual') return state.settings.source_lang;
  if (state.sourceLang) return state.sourceLang;
  return 'Automatische Erkennung';
});

const audioInputLabel = computed(() => {
  const labels = {
    stream: 'Browser-Mikrofon',
    pyaudio: 'PyAudio über Backend',
    alsa: 'ALSA über Backend'
  };
  return labels[state.settings.audio_input];
});

async function handleStart(): Promise<void> {
  const success = await start();
  if (!success) {
    await checkHealth();
  }
  Notify.create({
    type: success ? 'positive' : 'negative',
    message: success ? 'Dolmetscher gestartet.' : state.error || 'Start fehlgeschlagen.',
    timeout: success ? 2000 : 6000
  });
}

function handleStop(): void {
  stop();
  Notify.create({ type: 'info', message: 'Dolmetscher gestoppt.', timeout: 2000 });
}

async function translateManual(): Promise<void> {
  const success = await translateText(manualText.value);
  Notify.create({
    type: success ? 'positive' : 'negative',
    message: success ? 'Text übersetzt.' : state.error || 'Übersetzung fehlgeschlagen.',
    timeout: success ? 2000 : 6000
  });
}

function useOriginalText(): void {
  manualText.value = state.originalText;
  if (!manualText.value) {
    Notify.create({ type: 'warning', message: 'Es ist noch kein Originaltext vorhanden.', timeout: 2500 });
  }
}
</script>
