<template>
  <router-view />
</template>

<script setup lang="ts">
import { watch } from 'vue';
import { Dark } from 'quasar';
import { useInterpreterStore } from 'src/stores/interpreter';

const { state } = useInterpreterStore();

watch(
  () => state.settings.theme,
  (theme) => {
    Dark.set(theme === 'system' ? 'auto' : theme === 'dark');
  },
  { immediate: true }
);
</script>
