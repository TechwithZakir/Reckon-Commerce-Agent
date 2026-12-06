import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'CommandCenter', component: () => import('@/pages/CommandCenter.vue') },
  { path: '/inbox', name: 'Inbox', component: () => import('@/pages/Inbox.vue') },
  { path: '/inbox/:name', name: 'Conversation', component: () => import('@/pages/Inbox.vue'), props: true },
  { path: '/products', name: 'Products', component: () => import('@/pages/Products.vue') },
  { path: '/team', name: 'Team', component: () => import('@/pages/Team.vue') },
  { path: '/settings', name: 'Settings', component: () => import('@/pages/Settings.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export default createRouter({ history: createWebHistory('/ai'), routes })
