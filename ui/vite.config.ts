import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// In development the API is proxied so the browser sees one origin: the HttpOnly SameSite=Strict
// cookies then work without CORS. In production the same holds behind the load balancer.
const API = process.env.VITE_DEV_API_TARGET ?? 'http://localhost:8000';
const proxied = ['/auth', '/issues', '/admin', '/telemetry', '/health'];

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(proxied.map((p) => [p, { target: API, changeOrigin: false }])),
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['tests/setup.ts'],
    clearMocks: true,
  },
});
