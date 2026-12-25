import axios, { type AxiosRequestConfig } from "axios";

import type { TokenResponse } from "../types/api";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
export const UPLOAD_BASE_URL = (import.meta.env.VITE_UPLOAD_BASE_URL ?? "").replace(/\/+$/, "");

let accessToken: string | null = null;
let refreshPromise: Promise<TokenResponse | null> | null = null;

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 15000,
});

const refreshClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 15000,
});

const noRefreshPaths = [
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/logout",
];

type RetryableConfig = AxiosRequestConfig & { _retry?: boolean };

export function readCookie(name: string): string | null {
  const prefix = `${name}=`;
  const item = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : null;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function clearAccessToken(): void {
  accessToken = null;
}

export async function refreshSession(): Promise<TokenResponse | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  const promise = (async () => {
    try {
      const csrfToken = readCookie("csrf_token");
      if (!csrfToken) {
        clearAccessToken();
        window.dispatchEvent(new Event("auth:expired"));
        return null;
      }
      const response = await refreshClient.post<TokenResponse>(
        "/auth/refresh",
        null,
        { headers: { "X-CSRF-Token": csrfToken } },
      );
      setAccessToken(response.data.access_token);
      window.dispatchEvent(
        new CustomEvent("auth:refreshed", { detail: response.data.user }),
      );
      return response.data;
    } catch {
      clearAccessToken();
      window.dispatchEvent(new Event("auth:expired"));
      return null;
    }
  })();

  refreshPromise = promise;
  void promise.then(
    () => {
      if (refreshPromise === promise) {
        refreshPromise = null;
      }
    },
    () => {
      if (refreshPromise === promise) {
        refreshPromise = null;
      }
    },
  );

  return promise;
}

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error)) {
      return Promise.reject(error);
    }
    const original = error.config as RetryableConfig | undefined;
    if (
      error.response?.status !== 401 ||
      !original ||
      original._retry ||
      noRefreshPaths.some((path) => original.url?.includes(path))
    ) {
      return Promise.reject(error);
    }

    original._retry = true;
    const session = await refreshSession();
    if (!session) {
      return Promise.reject(error);
    }
    original.headers = {
      ...original.headers,
      Authorization: `Bearer ${session.access_token}`,
    };
    return api(original);
  },
);
