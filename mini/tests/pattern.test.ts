/**
 * 静态校验：小程序的登录路径只能走测试交换机，不得出现 wx.login。
 *
 * 这里不是在跑小程序，而是在守住“不走真实微信授权”这条交付约束；
 * 一旦有人把 wx.login 加回来，这个用例会立刻变红。
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, "..", "src");

function source(name: string): string {
  return readFileSync(join(SRC, name), "utf8");
}

test("会话夹具不调用 wx.login", () => {
  const text = source("session.ts");
  assert.equal(/wx\.login\s*\(/.test(text), false);
  assert.ok(text.includes("/api/mini/auth/exchange"));
});

test("源码里没有硬编码的 token 或密钥", () => {
  for (const name of ["session.ts", "types.ts"]) {
    const text = source(name);
    assert.equal(/Bearer\s+[A-Za-z0-9_.=-]{20,}/.test(text), false, name + " 含长 bearer 串");
    assert.equal(/MS_TOKEN_SECRET\s*=\s*["'][^"']+["']/.test(text), false, name + " 含硬编码密钥");
  }
});

test("小程序夹具使用 storage 键 ms.token，与 Python 侧一致", () => {
  assert.ok(source("session.ts").includes('STORAGE_KEY = "ms.token"'));
});