import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, beforeEach } from 'vitest';
import { applyLanguage } from '../i18n';
import { resetMockStore, setMockDelay, setMockSimFaults } from '../mock/mockApi';

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
// jsdom kennt weder ResizeObserver (recharts/Fluent) noch matchMedia
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;
if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener() {},
      removeListener() {},
      addEventListener() {},
      removeEventListener() {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}
window.scrollTo ??= () => {};

// Node ≥ 22 definiert ein eigenes (ohne --localstorage-file unbrauchbares) localStorage, das jsdom überschattet
if (typeof globalThis.localStorage?.clear !== 'function') {
  const store = new Map<string, string>();
  const ls: Storage = {
    get length() {
      return store.size;
    },
    clear: () => store.clear(),
    getItem: (k) => store.get(k) ?? null,
    key: (i) => [...store.keys()][i] ?? null,
    removeItem: (k) => void store.delete(k),
    setItem: (k, v) => void store.set(k, String(v)),
  };
  Object.defineProperty(globalThis, 'localStorage', { value: ls, configurable: true });
  Object.defineProperty(window, 'localStorage', { value: ls, configurable: true });
}

setMockDelay(0);

// Existing component tests assert German UI texts; i18n tests switch the language explicitly.
applyLanguage('de');

beforeEach(() => {
  localStorage.clear();
  applyLanguage('de');
  resetMockStore();
  setMockSimFaults({ latencyMs: 0 });
});

afterEach(() => cleanup());
