import type { TokenResponse, User } from "../types/api";
import { api, readCookie, setAccessToken } from "./api";

export async function loginRequest(
  username: string,
  password: string,
): Promise<TokenResponse> {
  const response = await api.post<TokenResponse>(
    "/auth/login",
    { username, password },
    { withCredentials: true },
  );
  setAccessToken(response.data.access_token);
  return response.data;
}

export async function registerRequest(
  username: string,
  password: string,
): Promise<User> {
  const response = await api.post<User>("/auth/register", {
    username,
    password,
  });
  return response.data;
}

export async function fetchMe(): Promise<User> {
  const response = await api.get<User>("/auth/me");
  return response.data;
}

export async function logoutRequest(): Promise<void> {
  const csrfToken = readCookie("csrf_token");
  await api.post(
    "/auth/logout",
    null,
    csrfToken ? { headers: { "X-CSRF-Token": csrfToken } } : undefined,
  );
}
