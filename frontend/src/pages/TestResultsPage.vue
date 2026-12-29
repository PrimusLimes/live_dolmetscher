<template>
  <q-page class="q-pa-md q-pa-lg-md">
    <div class="page-max">
      <div class="row items-start justify-between q-col-gutter-md q-mb-md">
        <div>
          <h1 class="text-h4 text-weight-medium q-my-none">Testergebnisse</h1>
          <div class="text-grey-7 q-mt-xs">Latenzmessungen aus dem Test-Modus</div>
        </div>
        <div class="row q-col-gutter-sm">
          <q-btn
            color="primary"
            no-caps
            icon="refresh"
            label="Aktualisieren"
            :loading="loading"
            @click="load"
          />
        </div>
      </div>

      <q-card flat bordered class="q-pa-md q-mb-md">
        <div class="row q-col-gutter-md items-end">
          <div class="col-12 col-md-6">
            <q-input
              v-model="backendUrl"
              outlined
              label="Backend-URL"
              hint="Die Messdaten werden vom selben Backend wie die Anwendung geladen."
              @keyup.enter="load"
            />
          </div>
          <div class="col-12 col-md-3">
            <q-select
              v-model.number="limit"
              :options="limitOptions"
              outlined
              emit-value
              map-options
              label="Anzahl der Messungen"
            />
          </div>
          <div class="col-12 col-md-3">
            <q-btn color="primary" icon="refresh" label="Laden" no-caps @click="load" />
          </div>
        </div>
        <div class="text-caption text-grey-7 q-mt-sm">
          Direktabruf:
          <a :href="apiUrl" target="_blank" rel="noopener">JSON-Endpunkt öffnen</a>
        </div>
      </q-card>

      <q-card flat bordered class="q-pa-md q-mb-md">
        <div class="row items-center justify-between q-mb-sm">
          <div>
            <div class="text-subtitle1">Filter &amp; Benchmark-Steuerung</div>
            <div class="text-caption text-grey-7">Grenze die ausgewerteten Messungen ein oder beginne mit einem leeren Datensatz.</div>
          </div>
          <q-badge v-if="filtersDirty" color="orange" text-color="black">Filter nicht gespeichert</q-badge>
        </div>
        <div class="row q-col-gutter-md q-mb-md">
          <div class="col-12 col-md-6">
            <q-input
              v-model="filters.search"
              outlined
              label="Text- oder Übersetzungs-Substring"
              hint="Groß-/Kleinschreibung wird ignoriert"
              clearable
            />
          </div>
          <div class="col-12 col-md-6">
            <div class="row q-col-gutter-md">
              <div class="col-6">
                <q-input v-model="filters.date_from" outlined type="date" label="Von (Datum)" />
              </div>
              <div class="col-6">
                <q-input v-model="filters.date_to" outlined type="date" label="Bis (Datum)" />
              </div>
            </div>
          </div>
        </div>
        <div class="row q-col-gutter-md q-mb-md">
          <div class="col-12 col-md-3">
            <q-select
              v-model="filters.engine"
              :options="translationEngineOptions"
              outlined
              emit-value
              map-options
              label="Übersetzungs-Engine"
              clearable
            />
          </div>
          <div class="col-12 col-md-3">
            <q-select
              v-model="filters.model"
              :options="modelOptions"
              outlined
              emit-value
              map-options
              label="Transkriptions-Modell"
              hint="Nur Modelle aus den Testdaten; local = lokales Whisper-Modell"
              clearable
            />
          </div>
          <div class="col-12 col-md-3">
            <q-select
              v-model="filters.compute_device"
              :options="computeDeviceOptions"
              outlined
              emit-value
              map-options
              label="Compute-Device"
              clearable
            />
          </div>
          <div class="col-12 col-md-3">
            <q-select
              v-model="filters.compute_type"
              :options="computeTypeOptions"
              outlined
              emit-value
              map-options
              label="Compute-Type"
              clearable
            />
          </div>
        </div>
        <div class="row q-col-gutter-md q-mb-md">
          <div class="col-12 col-md-3">
            <q-input
              v-model.number="filters.max_total_ms"
              outlined
              type="number"
              min="0"
              step="50"
              label="Max. Gesamtzeit (ms)"
            />
          </div>
          <div class="col-12 col-md-9 flex items-center text-caption text-grey-7">
            Filter wirken serverseitig (max. 1000 Messungen). Längere Läufe zuerst löschen, um klare Benchmarks zu erhalten.
          </div>
        </div>
        <div class="row q-col-gutter-sm items-center">
          <div class="col-auto">
            <q-btn color="primary" icon="filter_alt" label="Filter anwenden" no-caps :loading="loading" @click="load" />
          </div>
          <div class="col-auto">
            <q-btn flat icon="bookmark_add" label="Filter speichern" no-caps @click="saveFilters" />
          </div>
          <div class="col-auto">
            <q-btn flat icon="restart_alt" label="Filter zurücksetzen" no-caps @click="resetFilters" />
          </div>
          <q-space />
          <div class="col-auto">
            <q-btn
              outline
              color="negative"
              icon="delete"
              label="Testdaten löschen"
              no-caps
              :disable="resetInProgress"
              :loading="resetInProgress"
              @click="confirmResetMeasurements"
            />
          </div>
        </div>
        <div class="text-caption text-grey-7 q-mt-sm">
          Aktive Filter:
          <span v-if="activeFilterSummary.length">{{ activeFilterSummary.join(', ') }}</span>
          <span v-else>keine</span>
        </div>
      </q-card>

      <q-banner v-if="error" dense class="bg-red-1 text-negative q-mb-md" rounded>
        {{ error }}
      </q-banner>

      <div v-if="loading" class="row justify-center q-pa-lg">
        <q-spinner-dots color="primary" size="42px" />
      </div>

      <q-card v-else-if="measurements.length === 0" flat bordered class="q-pa-lg text-center">
        <q-icon name="query_stats" size="42px" color="grey-5" />
        <div class="text-h6 q-mt-sm">Noch keine Testmessungen</div>
        <div class="text-grey-7 q-mt-xs">
          Aktiviere den Test-Modus in den Einstellungen und zeichne einen Satz auf.
        </div>
        <q-btn class="q-mt-md" color="primary" no-caps label="Zu den Einstellungen" to="/settings" />
      </q-card>

      <template v-else>
        <q-card flat bordered class="q-pa-md q-mb-md benchmark-card">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-sm-6 col-md-3">
              <div class="stat-label">Messungen</div>
              <div class="stat-value">{{ measurements.length }}</div>
              <div class="stat-sub">Limit {{ limit }}</div>
            </div>
            <div class="col-12 col-sm-6 col-md-3">
              <div class="stat-label">Ø Gesamt</div>
              <div class="stat-value">{{ formatDuration(benchmarkStats.avgTotal) }}</div>
              <div class="stat-sub">p95 {{ formatDuration(benchmarkStats.p95Total) }}</div>
            </div>
            <div class="col-12 col-sm-6 col-md-3">
              <div class="stat-label">Recording → Text</div>
              <div class="stat-value">{{ formatDuration(benchmarkStats.avgTranscription) }}</div>
              <div class="stat-sub">Min {{ formatDuration(benchmarkStats.minTotal) }}</div>
            </div>
            <div class="col-12 col-sm-6 col-md-3">
              <div class="stat-label">Text → Übersetzung</div>
              <div class="stat-value">{{ formatDuration(benchmarkStats.avgTranslation) }}</div>
              <div class="stat-sub">Max {{ formatDuration(benchmarkStats.maxTotal) }}</div>
            </div>
          </div>
          <div class="text-caption text-grey-7 q-mt-sm">
            Letzte Messung: {{ benchmarkStats.lastCreatedAt ? formatDate(benchmarkStats.lastCreatedAt) : 'unbekannt' }}
          </div>
        </q-card>

        <div class="test-results-table" :class="{ 'is-resizing': isResizing }">
          <div class="row items-center justify-between q-mb-sm">
            <div class="text-caption text-grey-7">Spaltenbreite mit dem Griff am rechten Rand der Überschrift ziehen.</div>
            <q-btn flat dense no-caps icon="restart_alt" label="Standardbreiten" @click="resetColumnWidths" />
          </div>
          <table class="q-table q-table--dense" :style="tableStyle">
            <colgroup>
              <col v-for="column in columns" :key="column.name" :style="{ width: `${columnWidths[column.name]}px` }" />
            </colgroup>
            <thead>
              <tr>
                <th v-for="column in columns" :key="column.name" scope="col" @click="sortBy(column.name)">
                  {{ column.label }}
                  <span v-if="sortKey === column.name">{{ sortDirection === 'asc' ? '▲' : '▼' }}</span>
                  <span
                    class="column-resizer"
                    role="separator"
                    aria-label="Spaltenbreite verändern"
                    title="Spaltenbreite ziehen"
                    @pointerdown.stop="startColumnResize($event, column)"
                    @click.stop
                  ></span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="measurement in sortedMeasurements" :key="measurement.id">
                <td
                  v-for="column in columns"
                  :key="column.name"
                  :class="{ 'text-preserve': column.name === 'text' || column.name === 'translation' }"
                >
                  {{ formatCell(measurement, column) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useQuasar } from 'quasar';
import {
  clearTestMeasurements,
  errorMessage,
  getTestMeasurementModels,
  getTestMeasurements,
  type TestMeasurementsQuery
} from 'src/services/api';
import { useInterpreterStore } from 'src/stores/interpreter';
import {
  COMPUTE_DEVICES,
  COMPUTE_TYPES,
  TRANSLATION_ENGINES,
  type TestMeasurement,
  type TestMeasurementModel
} from 'src/types/interpreter';

type TableColumn = {
  name: keyof TestMeasurement;
  label: string;
  field: keyof TestMeasurement;
};

interface ResultFilters {
  engine: string | null;
  model: string | null;
  compute_device: string | null;
  compute_type: string | null;
  search: string;
  date_from: string | null;
  date_to: string | null;
  max_total_ms: number | null;
}

interface BenchmarkStats {
  avgTranscription: number | null;
  avgTranslation: number | null;
  avgTotal: number | null;
  p95Total: number | null;
  minTotal: number | null;
  maxTotal: number | null;
  lastCreatedAt: string | null;
}

type SelectOption = { label: string; value: string | null };

const COLUMN_WIDTHS_STORAGE_KEY = 'live-dolmetscher.test-results-column-widths';
const FILTER_STORAGE_KEY = 'live-dolmetscher.test-results-filters';

const { state } = useInterpreterStore();
const $q = useQuasar();

const backendUrl = ref(state.backendUrl);
const measurements = ref<TestMeasurement[]>([]);
const loading = ref(false);
const error = ref('');
const resetInProgress = ref(false);
const measurementModels = ref<TestMeasurementModel[]>([]);
const limit = ref(100);
const limitOptions = [25, 50, 100, 500].map((value) => ({ label: String(value), value }));
const sortKey = ref<keyof TestMeasurement>('created_at');
const sortDirection = ref<'asc' | 'desc'>('desc');

const savedFilters = ref<ResultFilters>(loadSavedFilters());
const filters = ref<ResultFilters>({ ...savedFilters.value });

const filtersDirty = computed(() => JSON.stringify(filters.value) !== JSON.stringify(savedFilters.value));

const columns: TableColumn[] = [
  { name: 'created_at', label: 'Datum', field: 'created_at' },
  { name: 'text', label: 'Text', field: 'text' },
  { name: 'transcription_duration_ms', label: 'Transkription', field: 'transcription_duration_ms' },
  { name: 'translation_duration_ms', label: 'Übersetzung', field: 'translation_duration_ms' },
  { name: 'total_duration_ms', label: 'Gesamt', field: 'total_duration_ms' },
  { name: 'model', label: 'Whisper-Modell', field: 'model' },
  { name: 'compute_device', label: 'CompDev', field: 'compute_device' },
  { name: 'compute_type', label: 'CompType', field: 'compute_type' },
  { name: 'translation_engine', label: 'TransEngine', field: 'translation_engine' }
];

const DEFAULT_COLUMN_WIDTHS: Record<string, number> = {
  created_at: 190,
  text: 340,
  transcription_duration_ms: 155,
  translation_duration_ms: 165,
  total_duration_ms: 120,
  model: 140,
  compute_device: 145,
  compute_type: 135,
  translation_engine: 180
};
const columnWidths = ref<Record<string, number>>({ ...DEFAULT_COLUMN_WIDTHS });
const isResizing = ref(false);
let resizeCleanup: (() => void) | null = null;

const apiUrl = computed(() => {
  const query = buildQueryParams();
  return `${backendUrl.value.replace(/\/+$/, '')}/api/test-measurements?${query.toString()}`;
});

const totalColumnWidth = computed(() =>
  columns.reduce((total, column) => total + (columnWidths.value[column.name] ?? 100), 0)
);
const tableStyle = computed(() => ({
  minWidth: `${totalColumnWidth.value}px`,
  width: `${totalColumnWidth.value}px`
}));

const translationEngineOptions = computed(() =>
  buildSelectOptions(
    'Alle Engines',
    TRANSLATION_ENGINES,
    measurements.value.map((item) => item.translation_engine),
    filters.value.engine
  )
);
const modelOptions = computed<SelectOption[]>(() => {
  const byModel = new Map<string, TestMeasurementModel>();
  for (const item of measurementModels.value) {
    const model = item.model.trim();
    if (!model) continue;
    const existing = byModel.get(model);
    if (!existing || (item.stt_engine === 'local' && existing.stt_engine !== 'local')) {
      byModel.set(model, { ...item, model });
    }
  }

  const options: SelectOption[] = [{ label: 'Alle Transkriptions-Modelle', value: null }];
  const sortedModels = [...byModel.values()].sort((left, right) =>
    left.model.localeCompare(right.model, 'de', { sensitivity: 'base', numeric: true })
  );
  for (const item of sortedModels) {
    options.push({
      label: item.stt_engine === 'local' ? `local: ${item.model}` : item.model,
      value: item.model
    });
  }
  return options;
});
const computeDeviceOptions = computed(() =>
  buildSelectOptions(
    'Alle Devices',
    COMPUTE_DEVICES,
    measurements.value.map((item) => item.compute_device),
    filters.value.compute_device
  )
);
const computeTypeOptions = computed(() =>
  buildSelectOptions(
    'Alle Compute-Typen',
    COMPUTE_TYPES,
    measurements.value.map((item) => item.compute_type),
    filters.value.compute_type
  )
);

const activeFilterSummary = computed(() => {
  const summary: string[] = [];
  if (filters.value.engine) summary.push(`Engine ${filters.value.engine}`);
  if (filters.value.model) summary.push(`Transkriptions-Modell ${filters.value.model}`);
  if (filters.value.compute_device) summary.push(`Device ${filters.value.compute_device}`);
  if (filters.value.compute_type) summary.push(`Type ${filters.value.compute_type}`);
  const trimmed = filters.value.search.trim();
  if (trimmed) summary.push(`Text enthält „${trimmed}”`);
  if (filters.value.date_from) summary.push(`ab ${filters.value.date_from}`);
  if (filters.value.date_to) summary.push(`bis ${filters.value.date_to}`);
  if (typeof filters.value.max_total_ms === 'number' && filters.value.max_total_ms >= 0) {
    summary.push(`Gesamt ≤ ${filters.value.max_total_ms} ms`);
  }
  return summary;
});

const sortedMeasurements = computed(() => {
  return [...measurements.value].sort((left, right) => {
    const leftValue = left[sortKey.value];
    const rightValue = right[sortKey.value];
    if (leftValue == null && rightValue == null) return 0;
    if (leftValue == null) return 1;
    if (rightValue == null) return -1;
    const factor = sortDirection.value === 'asc' ? 1 : -1;
    if (typeof leftValue === 'number' && typeof rightValue === 'number') {
      return (leftValue - rightValue) * factor;
    }
    return String(leftValue).localeCompare(String(rightValue), 'de') * factor;
  });
});

const benchmarkStats = computed<BenchmarkStats>(() => {
  const dataset = measurements.value;
  const transcriptionValues = dataset
    .map((item) => item.transcription_duration_ms)
    .filter(isFiniteNumber);
  const translationValues = dataset
    .map((item) => item.translation_duration_ms)
    .filter(isFiniteNumber);
  const totalValues = dataset.map((item) => item.total_duration_ms).filter(isFiniteNumber);
  const lastEntry = dataset.at(0)?.created_at ?? null;
  return {
    avgTranscription: average(transcriptionValues),
    avgTranslation: average(translationValues),
    avgTotal: average(totalValues),
    p95Total: percentile(totalValues, 0.95),
    minTotal: totalValues.length ? Math.min(...totalValues) : null,
    maxTotal: totalValues.length ? Math.max(...totalValues) : null,
    lastCreatedAt: lastEntry,
  };
});

function buildSelectOptions(
  label: string,
  canonical: readonly string[],
  dynamicValues: (string | null)[],
  current: string | null
): SelectOption[] {
  const options: SelectOption[] = [{ label, value: null }];
  const seen = new Set<string>();
  for (const value of canonical) {
    if (seen.has(value)) continue;
    options.push({ label: value, value });
    seen.add(value);
  }
  for (const value of dynamicValues) {
    if (!value || seen.has(value)) continue;
    options.push({ label: value, value });
    seen.add(value);
  }
  if (current && !seen.has(current)) {
    options.push({ label: current, value: current });
  }
  return options;
}

function defaultFilters(): ResultFilters {
  return {
    engine: null,
    model: null,
    compute_device: null,
    compute_type: null,
    search: '',
    date_from: null,
    date_to: null,
    max_total_ms: null,
  };
}

function loadSavedFilters(): ResultFilters {
  if (typeof window === 'undefined') return defaultFilters();
  try {
    const raw = window.localStorage.getItem(FILTER_STORAGE_KEY);
    if (!raw) return defaultFilters();
    const saved = JSON.parse(raw) as Partial<ResultFilters>;
    return { ...defaultFilters(), ...saved };
  } catch {
    return defaultFilters();
  }
}

function persistFilters(value: ResultFilters): void {
  try {
    window.localStorage.setItem(FILTER_STORAGE_KEY, JSON.stringify(value));
  } catch {
    /* ignore persistence errors */
  }
}

function saveFilters(): void {
  savedFilters.value = { ...filters.value };
  persistFilters(savedFilters.value);
  $q.notify({ type: 'positive', message: 'Filter gespeichert' });
}

function resetFilters(): void {
  const defaults = defaultFilters();
  filters.value = { ...defaults };
  savedFilters.value = { ...defaults };
  persistFilters(defaults);
  $q.notify({ type: 'info', message: 'Filter zurückgesetzt' });
  void load();
}

function readColumnWidths(): void {
  try {
    const raw = window.localStorage.getItem(COLUMN_WIDTHS_STORAGE_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw) as Record<string, unknown>;
    for (const column of columns) {
      const value = saved[column.name];
      if (typeof value === 'number' && Number.isFinite(value)) {
        columnWidths.value[column.name] = Math.min(600, Math.max(60, Math.round(value)));
      }
    }
  } catch {
    // Invalid local preferences fall back to the defaults.
  }
}

function saveColumnWidths(): void {
  try {
    window.localStorage.setItem(COLUMN_WIDTHS_STORAGE_KEY, JSON.stringify(columnWidths.value));
  } catch {
    // Width changes still apply for the current session.
  }
}

function resetColumnWidths(): void {
  columnWidths.value = { ...DEFAULT_COLUMN_WIDTHS };
  saveColumnWidths();
}

function startColumnResize(event: PointerEvent, column: TableColumn): void {
  event.preventDefault();
  event.stopPropagation();
  const startX = event.clientX;
  const startWidth = columnWidths.value[column.name] ?? 100;
  isResizing.value = true;

  const onMove = (moveEvent: PointerEvent): void => {
    columnWidths.value[column.name] = Math.min(600, Math.max(60, startWidth + moveEvent.clientX - startX));
  };
  const onUp = (): void => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    isResizing.value = false;
    resizeCleanup = null;
    saveColumnWidths();
  };
  resizeCleanup = onUp;
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp, { once: true });
}

function sortBy(field: keyof TestMeasurement): void {
  if (sortKey.value === field) {
    sortDirection.value = sortDirection.value === 'asc' ? 'desc' : 'asc';
  } else {
    sortKey.value = field;
    sortDirection.value = 'asc';
  }
}

function toApiFilters(): TestMeasurementsQuery {
  const trimmed = filters.value.search.trim();
  const maxTotal =
    typeof filters.value.max_total_ms === 'number' && filters.value.max_total_ms >= 0
      ? filters.value.max_total_ms
      : null;
  return {
    limit: limit.value,
    engine: filters.value.engine,
    model: filters.value.model,
    compute_device: filters.value.compute_device,
    compute_type: filters.value.compute_type,
    search: trimmed || null,
    date_from: filters.value.date_from ? `${filters.value.date_from}T00:00:00` : null,
    date_to: filters.value.date_to ? `${filters.value.date_to}T23:59:59.999` : null,
    max_total_ms: maxTotal,
  };
}

function buildQueryParams(): URLSearchParams {
  const params = new URLSearchParams();
  const payload = toApiFilters();
  params.set('limit', String(payload.limit ?? limit.value));
  const entries: Array<[string, string | number | null | undefined]> = [
    ['engine', payload.engine],
    ['model', payload.model],
    ['compute_device', payload.compute_device],
    ['compute_type', payload.compute_type],
    ['search', payload.search],
    ['date_from', payload.date_from],
    ['date_to', payload.date_to],
    ['max_total_ms', payload.max_total_ms],
  ];
  for (const [key, value] of entries) {
    if (value === null || value === undefined || value === '') continue;
    params.set(key, String(value));
  }
  return params;
}

async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    // Load the unfiltered model catalog first. The visible measurements may be
    // filtered, but the filter choices must still contain every model in the DB.
    measurementModels.value = await getTestMeasurementModels(backendUrl.value);
    measurements.value = await getTestMeasurements(backendUrl.value, toApiFilters());
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function formatDuration(value: number | null | undefined): string {
  return value == null ? '-' : `${value.toFixed(0)} ms`;
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('de-DE');
}

function formatCell(measurement: TestMeasurement, column: TableColumn): string {
  const value = measurement[column.field];
  if (column.name === 'created_at') return formatDate(String(value ?? ''));
  if (column.name.endsWith('_duration_ms')) return formatDuration(value as number | null);
  return value == null || value === '' ? '—' : String(value);
}

function average(values: number[]): number | null {
  if (!values.length) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function percentile(values: number[], p: number): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const index = (sorted.length - 1) * p;
  const lower = Math.floor(index);
  const upper = Math.ceil(index);
  if (lower === upper) return sorted[lower];
  return sorted[lower] + (sorted[upper] - sorted[lower]) * (index - lower);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function confirmResetMeasurements(): void {
  $q.dialog({
    title: 'Messdaten löschen?',
    message: 'Alle gespeicherten Testmessungen werden entfernt. Diese Aktion kann nicht rückgängig gemacht werden.',
    cancel: 'Abbrechen',
    persistent: true,
    ok: { label: 'Ja, löschen', color: 'negative', unelevated: true },
  }).onOk(() => {
    void resetMeasurements();
  });
}

async function resetMeasurements(): Promise<void> {
  error.value = '';
  resetInProgress.value = true;
  try {
    const { deleted } = await clearTestMeasurements(backendUrl.value);
    const message = deleted > 0 ? `${deleted} Testdaten gelöscht` : 'Keine Testdaten vorhanden';
    $q.notify({ type: 'positive', message });
    measurements.value = [];
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
    $q.notify({ type: 'negative', message: error.value });
  } finally {
    resetInProgress.value = false;
  }
}

onMounted(() => {
  readColumnWidths();
  filters.value = { ...savedFilters.value };
  void load();
});

onBeforeUnmount(() => {
  resizeCleanup?.();
});
</script>

<style scoped>
.test-results-table {
  overflow-x: auto;
}

.test-results-table table {
  min-width: 1050px;
  table-layout: fixed;
}

.test-results-table th {
  position: relative;
  cursor: pointer;
  white-space: nowrap;
}

.column-resizer {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 10px;
  cursor: col-resize;
  touch-action: none;
}

.column-resizer::after {
  content: '';
  position: absolute;
  top: 4px;
  bottom: 4px;
  right: 4px;
  width: 2px;
  background: var(--q-primary);
  opacity: 0.45;
}

.is-resizing {
  user-select: none;
}

.test-results-table td {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.text-preserve {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.benchmark-card .stat-label {
  font-size: 0.85rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--q-secondary-text-color, #6b6b6b);
}

.benchmark-card .stat-value {
  font-size: 1.5rem;
  font-weight: 600;
}

.benchmark-card .stat-sub {
  font-size: 0.85rem;
  color: var(--q-secondary-text-color, #6b6b6b);
}
</style>
