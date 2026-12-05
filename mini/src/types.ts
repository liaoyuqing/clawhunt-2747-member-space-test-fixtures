/** 小程序端会员身份夹具的类型定义（测试用，不含任何真实微信逻辑）。 */

export type EnvName = "test" | "prod";

export interface MiniLoginOptions {
  /** 测试环境桩后端地址，例如 http://127.0.0.1:18080。 */
  baseUrl: string;
  /** true 换已认证会员，false 换未认证会员。 */
  certified: boolean;
  /** 可选的测试登录码覆盖，默认由 certified 决定。 */
  code?: string;
  /** 请求超时（毫秒），默认 10000。 */
  timeoutMs?: number;
}

export interface MiniSession {
  token: string;
  memberId: string;
  displayName: string;
  certified: boolean;
  expiresAt: number;
  baseUrl: string;
}

export interface CertificationBody {
  member_id: string;
  certified: boolean;
  status: "verified" | "not_submitted";
  verified_at: string | null;
  checked_at_epoch: number;
}

export interface MiniMeBody {
  member_id: string;
  display_name: string;
  org_id: string;
  certified: boolean;
  verified_at: string | null;
}

export interface TokenStorage {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}
