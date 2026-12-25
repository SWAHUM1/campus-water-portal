import axios from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TokenResponse } from "../types/api";

vi.mock("axios", () => ({
  default: {
    create: vi.fn(),
  },
}));

const apiClient = {
  interceptors: {
    request: { use: vi.fn() },
    response: { use: vi.fn() },
  },
};

const refreshClient = {
  post: vi.fn(),
};

const session: TokenResponse = {
  access_token: "fresh-token",
  token_type: "bearer",
  expires_in: 1800,
  user: {
    id: 1,
    username: "viewer",
    role: "viewer",
    is_active: true,
    created_at: "2026-01-01T00:00:00Z",
    last_login_at: null,
  },
};

let expiredHandler: (() => void) | null = null;

async function loadApi() {
  vi.resetModules();
  vi.mocked(axios.create)
    .mockReturnValueOnce(apiClient as never)
    .mockReturnValueOnce(refreshClient as never);
  return import("../services/api");
}

describe("API refresh client", () => {
  beforeEach(() => {
    vi.mocked(axios.create).mockReset();
    refreshClient.post.mockReset();
    document.cookie = "csrf_token=; Max-Age=0; path=/";
    expiredHandler = vi.fn();
    window.addEventListener("auth:expired", expiredHandler);
  });

  afterEach(() => {
    if (expiredHandler) {
      window.removeEventListener("auth:expired", expiredHandler);
    }
  });

  it("returns null and allows a later refresh when the CSRF cookie is missing", async () => {
    const api = await loadApi();

    await expect(api.refreshSession()).resolves.toBeNull();
    await expect(api.refreshSession()).resolves.toBeNull();

    expect(expiredHandler).toHaveBeenCalledTimes(2);
    expect(refreshClient.post).not.toHaveBeenCalled();
  });

  it("refreshes with the CSRF header and stores the access token in memory", async () => {
    document.cookie = "csrf_token=csrf-value; path=/";
    refreshClient.post.mockResolvedValue({ data: session });
    const api = await loadApi();

    await expect(api.refreshSession()).resolves.toEqual(session);

    expect(refreshClient.post).toHaveBeenCalledWith("/auth/refresh", null, {
      headers: { "X-CSRF-Token": "csrf-value" },
    });
    expect(api.getAccessToken()).toBe("fresh-token");
  });

  it("clears the access token and emits auth:expired when refresh fails", async () => {
    document.cookie = "csrf_token=csrf-value; path=/";
    refreshClient.post.mockRejectedValue(new Error("refresh rejected"));
    const api = await loadApi();

    await expect(api.refreshSession()).resolves.toBeNull();

    expect(api.getAccessToken()).toBeNull();
    expect(expiredHandler).toHaveBeenCalledTimes(1);
  });
});
