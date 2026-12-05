/**
 * 小程序端会话夹具：只走测试环境专用登录接口 POST /api/mini/auth/exchange。
 *
 * 真实小程序会用微信登录接口拿 code 再调后端换 session；本夹具刻意不碰
 * 微信登录接口，也不接受任何微信授权 code —— 那个接口只在 MS_ENV=test 的进程里
 * 存在，非测试环境返回 404（见 mini/tests/fixture.test.ts 的用例）。
 */

import type { CertificationBody, MiniLoginOptions, MiniMeBody, MiniSession, TokenStorage } from "./types";

export const STORAGE_KEY = "ms.token";

const DEFAULT_TIMEOUT_MS = 10000;

export function testLoginCode(certified: boolean): string {
  return certified ? "mini-code-certified" : "mini-code-unverified";
}

export function maskToken(token: string): string {
  // First six characters only: the length is not printed either.
  if (!token) {
    return "<none>";
  }
  return token.slice(0, 6) + "...";
}

function trimBase(baseUrl: string): string {
  return baseUrl.replace(/\/+$/, "");
}

async function postJson(url: string, body: unknown, token: string | null, timeoutMs: number): Promise<Response> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (token) {
    headers.authorization = "Bearer " + token;
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
}

async function getJson<T>(url: string, token: string, timeoutMs: number): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      headers: { authorization: "Bearer " + token },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error("GET " + url + " -> " + String(response.status));
    }
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * 换取会员 session。测试码由 certified 决定；接口不存在时抛错而不是静默降级，
 * 这样在非测试环境跑夹具会立刻暴露。
 */
export async function loginMiniMember(options: MiniLoginOptions): Promise<MiniSession> {
  const baseUrl = trimBase(options.baseUrl);
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const code = options.code ?? testLoginCode(options.certified);
  const response = await postJson(baseUrl + "/api/mini/auth/exchange", { code }, null, timeoutMs);
  if (response.status === 404) {
    throw new Error("test-only mini login endpoint is absent (404) at " + baseUrl);
  }
  if (!response.ok) {
    throw new Error("mini exchange failed: " + String(response.status) + " " + (await response.text()));
  }
  const body = (await response.json()) as {
    token: string;
    member_id: string;
    display_name: string;
    certified: boolean;
    expires_at: number;
  };
  const session: MiniSession = {
    token: body.token,
    memberId: body.member_id,
    displayName: body.display_name,
    certified: body.certified,
    expiresAt: body.expires_at,
    baseUrl,
  };
  console.log(
    "[mini-fixture] login member=" + session.memberId + " certified=" + String(session.certified) +
      " token=" + maskToken(session.token),
  );
  return session;
}

/** 会话持久化到小程序 storage，键名与 Python 侧保持一致。 */
export function saveSession(session: MiniSession, storage: TokenStorage): void {
  storage.set(STORAGE_KEY, session.token);
}

export function readToken(storage: TokenStorage): string | null {
  return storage.get(STORAGE_KEY);
}

export function createMemoryStorage(initial: string | null = null): TokenStorage {
  let value = initial;
  return {
    get(key: string): string | null {
      return key === STORAGE_KEY ? value : null;
    },
    set(key: string, next: string): void {
      if (key === STORAGE_KEY) {
        value = next;
      }
    },
    remove(key: string): void {
      if (key === STORAGE_KEY) {
        value = null;
      }
    },
  };
}

export interface MiniApi {
  me(): Promise<MiniMeBody>;
  certification(): Promise<CertificationBody>;
}

/** 用会员 session 建一个小 API 封装，等价于 Python 侧的 httpx 客户端。 */
export function createMiniApi(session: MiniSession, storage?: TokenStorage): MiniApi {
  const token = (): string => (storage ? readToken(storage) : null) ?? session.token;
  return {
    me: () => getJson<MiniMeBody>(session.baseUrl + "/api/mini/member/me", token(), DEFAULT_TIMEOUT_MS),
    certification: () =>
      getJson<CertificationBody>(session.baseUrl + "/api/mini/member/certification", token(), DEFAULT_TIMEOUT_MS),
  };
}