import axios, { type AxiosError } from 'axios';
import { ApiError, type ApiErrorPayload } from '../types/api';

const TOKEN_KEY = 'lai_lcs_access_token';
const REFRESH_TOKEN_KEY = 'lai_lcs_refresh_token';

export function getStoredAccessToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredTokens(accessToken: string, refreshToken?: string): void {
  try {
    localStorage.setItem(TOKEN_KEY, accessToken);
    if (refreshToken) {
      localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
    }
  } catch {
    // Ignore storage quota / sandbox restrictions
  }
}

export function clearStoredTokens(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  } catch {
    // Ignore
  }
}

export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json; charset=utf-8',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = getStoredAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorPayload>) => {
    const status = error.response?.status ?? 500;
    const data = error.response?.data;

    if (status === 401 && error.config && !error.config.url?.includes('/auth/')) {
      clearStoredTokens();
    }

    const payload: ApiErrorPayload =
      data && typeof data.code === 'string' && typeof data.message === 'string'
        ? {
            code: data.code,
            message: data.message,
            details: data.details ?? null,
          }
        : {
            code: status === 503 ? 'INFERENCE_UNAVAILABLE' : 'INTERNAL_ERROR',
            message: error.message || '网络请求失败，请检查后端服务状态',
            details: null,
          };

    return Promise.reject(new ApiError(status, payload));
  },
);
