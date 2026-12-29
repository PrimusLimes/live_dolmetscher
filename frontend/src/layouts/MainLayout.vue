<template>
  <q-layout view="hHh lpR fFf">
    <q-header elevated class="bg-primary text-white">
      <q-toolbar>
        <q-toolbar-title class="row items-center no-wrap">
          <img :src="appIcon" alt="" aria-hidden="true" class="app-logo q-mr-sm" />
          <span>Live-Dolmetscher</span>
        </q-toolbar-title>

        <q-btn
          flat
          no-caps
          icon="record_voice_over"
          label="Dolmetschen"
          to="/"
          exact
          class="q-mr-sm"
        />
        <q-btn flat no-caps icon="query_stats" label="Testergebnisse" to="/test-results" class="q-mr-sm" />
        <q-btn flat no-caps icon="settings" label="Einstellungen" to="/settings" />
      </q-toolbar>
    </q-header>

    <q-page-container>
      <router-view />
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { onBeforeUnmount } from 'vue';
import { useInterpreterStore } from 'src/stores/interpreter';
import appIcon from 'src/components/thm_live_dolmetscher.png';

const { dispose } = useInterpreterStore();

onBeforeUnmount(() => dispose());
</script>

<style scoped>
.app-logo {
  width: 28px;
  height: 28px;
  object-fit: contain;
}
</style>
