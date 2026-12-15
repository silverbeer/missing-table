// Initialize Faro observability first (before any other app code)
import { initFaro } from './faro';
initFaro();

import { createApp } from 'vue';
import { createWebHistory } from 'vue-router';
import App from './App.vue';
import './style.css';
// Side-effect import: registers the PWA service worker (no-op in dev).
import './composables/usePwaUpdate';
// Side-effect import: captures `beforeinstallprompt` before the app mounts.
// Chromium fires it early and offers it once, so a listener registered from a
// component can miss it entirely (SB-813).
import './composables/useInstallPrompt';
import { installChunkErrorHandler } from './utils/lazyView';
import { isRenderPath } from './utils/renderCard';
import { createAppRouter, mountWhenReady } from './router';

// SB-439: recover from chunk 404s after a deploy instead of painting a blank
// pane. Covers modulepreload failures; lazyView() covers the loader itself.
installChunkErrorHandler();

// SB-2006: /render/card is the headless card renderer's page: one share
// card, no app. Loaded only on that path, so the app bundle is unchanged.
// `withRouter`: the app gets the router (SB-2167); the card renderer does not.
const mountApp = (app, { withRouter = false } = {}) => {
  // Conditionally load security plugin
  const DISABLE_SECURITY = import.meta.env.VITE_DISABLE_SECURITY === 'true';

  if (!DISABLE_SECURITY) {
    import('./plugins/security.js').then(SecurityPlugin => {
      app.use(SecurityPlugin.default, {
        csp: true, // Enable Content Security Policy
        performanceMonitoring: true, // Enable Vue performance monitoring
      });
    });
  }

  if (withRouter) {
    mountWhenReady(app, createAppRouter(createWebHistory()), '#app');
  } else {
    app.mount('#app');
  }
};

if (isRenderPath(window.location.pathname)) {
  import('./components/RenderCard.vue').then(m =>
    mountApp(createApp(m.default))
  );
} else {
  mountApp(createApp(App), { withRouter: true });
}
