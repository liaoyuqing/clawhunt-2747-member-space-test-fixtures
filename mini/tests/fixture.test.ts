/**
 * 小程序端夹具的自测：node --test（Node 内置 TS 剥离，无需构建）。
 *
 * 起点是一个已启动的桩后端（scripts/run_stub.py）。未提供 MS_STUB_BASE 时
 * 整个文件 skip，避免在没有服务时给出假绿灯。
 */

import test from "node:test";
import assert from "node:assert/strict";

import { createMemoryStorage, createMiniApi, loginMiniMember, maskToken, readToken, saveSession, testLoginCode } from "../src/session.ts";
import type { MiniSession } from "../src/types.ts";

const BASE = process.env.MS_STUB_BASE ?? "";
const skip = BASE ? false : "MS_STUB_BASE is not set";

test("未认证会员认证状态接口返回 certified=false", { skip }, async () => {
  const session = await loginMiniMember({ baseUrl: BASE, certified: false });
  assert.equal(session.certified, false);
  const body = await createMiniApi(session).certification();
  assert.equal(body.certified, false);
  assert.equal(body.status, "not_submitted");
  assert.equal(body.verified_at, null);
  assert.equal(body.member_id, session.memberId);
});

test("已认证会员认证状态接口返回 certified=true", { skip }, async () => {
  const session = await loginMiniMember({ baseUrl: BASE, certified: true });
  assert.equal(session.certified, true);
  const body = await createMiniApi(session).certification();
  assert.equal(body.certified, true);
  assert.equal(body.status, "verified");
  assert.ok(body.verified_at);
});

test("测试登录码只认桩后端种下的两组，微信 code 一律 401", { skip }, async () => {
  assert.equal(testLoginCode(true), "mini-code-certified");
  assert.equal(testLoginCode(false), "mini-code-unverified");
  for (const fake of ["wx-code-0001", "081Kq3Ga1abcXY0"]) {
    await assert.rejects(
      () => loginMiniMember({ baseUrl: BASE, certified: false, code: fake }),
      /mini exchange failed: 401/,
    );
  }
});

test("token 只以六位前缀出现在日志里", { skip }, async () => {
  const session = await loginMiniMember({ baseUrl: BASE, certified: false });
  const preview = maskToken(session.token);
  assert.match(preview, /^.{6}\.\.\.\(\d+ chars\)$/);
  assert.ok(!preview.includes(session.token));
  assert.equal(preview.length < session.token.length + 16, true);
});

test("会话可写入小程序 storage 并从 storage 复原", { skip }, async () => {
  const session = await loginMiniMember({ baseUrl: BASE, certified: true });
  const storage = createMemoryStorage();
  saveSession(session, storage);
  assert.equal(readToken(storage), session.token);
  const body = await createMiniApi(session, storage).me();
  assert.equal(body.member_id, session.memberId);
  assert.equal(body.certified, true);
});

test("接口不存在时抛错而不是静默降级", async () => {
  const dead = "http://127.0.0.1:9";
  await assert.rejects(
    () => loginMiniMember({ baseUrl: dead, certified: false, timeoutMs: 800 }),
    /(test-only mini login endpoint is absent|fetch failed|ECONNREFUSED|aborted)/i,
  );
});