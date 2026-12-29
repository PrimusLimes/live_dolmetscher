<template>
  <div class="row items-center q-col-gutter-xs color-field">
    <q-input
      :model-value="modelValue"
      outlined
      dense
      :label="label"
      placeholder="Theme-Standard"
      class="col"
      hint="Hex- oder CSS-Farbe; leer = Theme-Standard"
      @update:model-value="updateValue"
    />
    <input
      class="color-picker"
      type="color"
      :value="modelValue || fallback"
      :aria-label="`${label} auswählen`"
      @input="onColorInput"
    />
    <q-btn
      flat
      dense
      round
      icon="restart_alt"
      :title="`${label}: Theme-Standard`"
      aria-label="Theme-Standardfarbe zurücksetzen"
      @click="reset"
    />
  </div>
</template>

<script setup lang="ts">
defineProps<{
  modelValue: string;
  label: string;
  fallback: string;
}>();

const emit = defineEmits<{
  (event: 'update:modelValue', value: string): void;
}>();

function updateValue(value: unknown): void {
  emit('update:modelValue', value == null ? '' : String(value));
}

function onColorInput(event: Event): void {
  const target = event.target as HTMLInputElement;
  emit('update:modelValue', target.value);
}

function reset(): void {
  emit('update:modelValue', '');
}
</script>

<style scoped>
.color-field {
  margin-bottom: 12px;
}

.color-picker {
  width: 42px;
  height: 36px;
  padding: 2px;
  border: 1px solid var(--q-primary);
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
}
</style>
