import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('layouts/MainLayout.vue'),
    children: [
      {
        path: '',
        name: 'index',
        component: () => import('pages/IndexPage.vue')
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('pages/SettingsPage.vue')
      },
      {
        path: 'test-results',
        name: 'test-results',
        component: () => import('pages/TestResultsPage.vue')
      }
    ]
  },
  {
    path: '/:catchAll(.*)*',
    redirect: '/'
  }
];

export default routes;
