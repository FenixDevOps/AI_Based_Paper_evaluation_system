import axios from 'axios';

/**
 * Axios API client prepared for future backend integration (Phase 5).
 *
 * Current Phase 4 status: No backend server is connected yet.
 * All UI workflows run against clearly labelled local demonstration state
 * persisted in browser localStorage.
 */
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';
export const IS_BACKEND_CONNECTED = Boolean(API_BASE_URL);

export const apiClient = axios.create({
  baseURL: API_BASE_URL || 'http://localhost:8000/api',
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('gradelens_auth_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * Service placeholders documenting future FastAPI/backend contracts.
 * These are intentionally NOT wired to fake network calls.
 */
export const serviceStatus = {
  backendConnected: IS_BACKEND_CONNECTED,
  aiEnginePhase: 'Phase 1 & 2 (Python standalone in /evaluation)',
  ocrEnginePhase: 'Phase 3 (Python standalone in /ocr)',
  frontendMode: 'Phase 4 Demonstration Mode (localStorage)',
};
