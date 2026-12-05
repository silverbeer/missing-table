/**
 * Vue 3 Security Plugin
 *
 * Integrates client-side security monitoring with Vue.js application
 */

import securityMonitor from '../utils/security-monitor.js';
import { getApiBaseUrl } from '../config/api';
import { supabaseConfig } from '../config/supabase';
import { recordError } from '../faro';

/** A URL's origin for a CSP source list; '' when it is missing or invalid (SB-2028). */
export function cspOrigin(url) {
  try {
    return url ? new URL(url).origin : '';
  } catch {
    return '';
  }
}

const SecurityPlugin = {
  install(app, options = {}) {
    // Enable the security monitor
    securityMonitor.enable();

    // Make security monitor available globally
    app.config.globalProperties.$security = securityMonitor;
    app.provide('security', securityMonitor);

    // Set up Vue-specific error handling
    const originalErrorHandler = app.config.errorHandler;
    app.config.errorHandler = (err, instance, info) => {
      const componentName =
        instance?.$options?.name || instance?.$?.type?.name || 'Unknown';

      // Report Vue errors to security monitor
      securityMonitor.reportCustomEvent('vue_error', 'medium', {
        error: {
          message: err.message,
          stack: err.stack,
          name: err.name,
        },
        componentInfo: info,
        componentName,
        location: window.location.href,
      });

      // Record error metric for OTEL
      recordError('vue_error', {
        component: componentName,
        severity: 'medium',
      });

      // Call original handler if it exists
      if (originalErrorHandler) {
        originalErrorHandler(err, instance, info);
      } else {
        console.error('Vue Error:', err, info);
      }
    };

    // Set up Content Security Policy headers monitoring
    if (options.csp !== false) {
      this.setupCSPHeaders();
    }

    // Set up performance monitoring for Vue components
    if (options.performanceMonitoring !== false) {
      this.setupVuePerformanceMonitoring(app);
    }
  },

  setupCSPHeaders() {
    // Add CSP meta tag if not present
    if (!document.querySelector('meta[http-equiv="Content-Security-Policy"]')) {
      const cspMeta = document.createElement('meta');
      cspMeta.setAttribute('http-equiv', 'Content-Security-Policy');
      cspMeta.setAttribute('content', this.getCSPPolicy());
      document.head.appendChild(cspMeta);
    }
  },

  getCSPPolicy() {
    // Define a strict CSP policy
    // Use runtime API detection
    const apiUrl = getApiBaseUrl();
    // The OAuth consent page (SB-1970) calls Supabase Auth from the browser.
    const supabaseOrigin = cspOrigin(supabaseConfig?.url);

    const policy = [
      "default-src 'self'",
      "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com",
      "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net",
      "font-src 'self' https://fonts.gstatic.com",
      // blob: needed for client-side image previews (e.g. IG share card
      // photo picker uses URL.createObjectURL on the selected File).
      // Safe — blob URLs are scoped to the origin that created them.
      `img-src 'self' data: blob: https: ${apiUrl.startsWith('http://') ? 'http://127.0.0.1:*' : ''}`,
      `connect-src 'self' ${apiUrl} ${supabaseOrigin} https://api.github.com https://*.grafana.net ws: wss:`,
      "frame-src 'none'",
      "object-src 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "frame-ancestors 'none'",
      'block-all-mixed-content',
      'upgrade-insecure-requests',
    ].join('; ');

    return policy;
  },

  setupVuePerformanceMonitoring(app) {
    // Monitor component render times
    const originalMount = app.mount;
    app.mount = function (...args) {
      const start = performance.now();
      const result = originalMount.apply(this, args);
      const duration = performance.now() - start;

      if (duration > 1000) {
        // Slow mount (> 1 second)
        securityMonitor.reportCustomEvent('slow_component_mount', 'low', {
          duration,
          component: 'app_root',
          type: 'mount_performance',
        });
      }

      return result;
    };
  },
};

export default SecurityPlugin;
