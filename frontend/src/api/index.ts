import { config } from '../config';
import type { PmsApi } from './client';
import { httpApi } from './http';
import { mockApi } from '../mock/mockApi';

/** Zentrale API-Instanz: VITE_USE_MOCK=true → In-Memory-Mock, sonst HTTP gegen Backend/Gateway. */
export const api: PmsApi = config.useMock ? mockApi : httpApi;

export * from './types';
export { ApiError } from './client';
export type { PmsApi } from './client';
