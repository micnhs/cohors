/// <reference types="vitest" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Lokale Entwicklung: gleiche Pfade wie hinter dem App Gateway (/api → Backend, /gateway + /sim → EUDAMED-Gateway)
const backend = process.env.PMS_BACKEND_URL ?? 'http://localhost:8000';
const gateway = process.env.PMS_GATEWAY_URL ?? 'http://localhost:8100';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/gateway': { target: gateway, changeOrigin: true },
      '/sim': { target: gateway, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    chunkSizeWarningLimit: 2500,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    testTimeout: 20000,
    css: false,
    env: { VITE_USE_MOCK: 'true', VITE_AUTH_MODE: 'demo' },
  },
});
