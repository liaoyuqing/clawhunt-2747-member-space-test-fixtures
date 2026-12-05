# 会员空间平台 · 多角色登录态夹具与小程序会员身份夹具（工单 2747）

本仓库是**测试基础设施**：一套 pytest 夹具 + 一套小程序端 TypeScript 夹具，让端到端用例可以
「以某个角色的身份」打开浏览器、发接口请求，而不用在每个用例里手写登录。

- 8 个工作台角色：`sales_rep_a`、`sales_rep_b`、`ops_lead`、`site_head`、`member_manager`、`front_desk`、`finance`、`admin`
- 小程序会员身份：`mini_member(certified=True/False)`，走**测试环境专用**登录接口，不走真实微信授权
- 登录态缓存到 `.auth/<role>.json`（已进 `.gitignore`），过期自动重登
- 日志里 token 只打印前 6 位（输出形如 `eyJleH...`，不输出长度、不输出任何其它 token 信息）

所有账号、会所、会员都是虚构数据，仓库内不含任何真实个人信息、企业名称或客户名称。

## 仓库与版本

- 仓库地址：https://github.com/liaoyuqing/clawhunt-2747-member-space-test-fixtures （公开仓库，未登录即可匿名读取）
- 交付快照提交：`7d79ef9d61755746480818b0bb5e1987dd79b5f6`（该提交包含全部夹具代码、用例与 `docs/checks/` 证据；其后若还有提交，只改文档与证据日志，夹具代码与用例文件不变）
- 最新提交列表：https://github.com/liaoyuqing/clawhunt-2747-member-space-test-fixtures/commits/main
- 匿名可读实测（两次都返回 HTTP 200）：`https://codeload.github.com/liaoyuqing/clawhunt-2747-member-space-test-fixtures/tar.gz/refs/heads/main` 与 `https://raw.githubusercontent.com/liaoyuqing/clawhunt-2747-member-space-test-fixtures/main/README.md`

---

## 1. 依赖

| 组件 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.11+ | 夹具与桩后端 |
| FastAPI / uvicorn / pydantic | 0.115.6 / 0.34.0 / 2.10.4 | 桩后端（被夹具调用） |
| httpx | 0.27.2 | 夹具的 Bearer 客户端 |
| pytest | 8.4.2 | 用例运行器 |
| playwright（Python） | 1.64.1 | 浏览器上下文与 storageState |
| Node.js | 22.18+ / 24+ | 跑小程序端夹具自测（Node 内置 TS 类型剥离） |
| TypeScript | 5.9.x（devDependency） | 小程序端夹具类型检查 |

不需要 PostgreSQL、Redis 或任何外部服务：本单是夹具基础设施，桩后端把身份相关的 8 个接口
在进程内实现，夹具对外契约（Bearer token + 角色）与真实 S2-IAM 一致。

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
npm install          # 仅小程序端夹具自测需要
```

## 2. 运行与测试

```bash
# 一条命令跑完：pytest + 小程序端 node --test，并刷新 docs/checks 下的证据
python scripts/run_checks.py

# 只跑 Python 夹具用例（会自己拉起桩后端，端口随机）
python -m pytest -v

# 只跑小程序端夹具自测（需要先起一个桩后端）
python scripts/run_stub.py --ready-file .stub.json
$env:MS_STUB_BASE = (Get-Content .stub.json | ConvertFrom-Json).base_url   # PowerShell
node --test mini/tests/
```

预期输出：pytest 全绿（末行形如 `38 passed`），node `--test` 全绿（`pass 9`），
`docs/checks/summary.json` 里 `pytest_exit=0`、`node_test_exit=0`、`scan_exit=0`、`sanitize_exit=0`。
日志在写盘前会被 `scripts/sanitize_logs.py` 清洗，本机绝对路径与用户名一律替换为占位符。

## 3. 目录结构

```text
app/                    桩后端（虚构数据的 FastAPI 实现）
  main.py               /api/auth/login、/api/me、/api/mini/*、/api/test/tokens
  seed.py               8 个角色账号 + 2 个会员的虚构种子数据
  security.py           HMAC token 签发/校验、token_preview（只暴露 6 位）
  settings.py           只从环境变量读配置（MS_ENV / MS_TOKEN_SECRET / MS_TEST_PASSWORD）
  store.py              会话登记与吊销（内存版，仅桩后端）
  static/index.html     浏览器上下文里被打开的最小页面，用 localStorage token 调 /api/me
scripts/
  run_stub.py           在随机回环端口启动桩后端，写出 ready 文件（不含密钥）
  run_checks.py         一键复现：pytest → node --test → 凭证扫描 → docs/checks/summary.json
  scan_tokens.py        AC3 独立扫描：只扫 git 跟踪的文本，查 Bearer 长串与凭证前缀
  sanitize_logs.py      发布前清洗证据日志（抹掉本机绝对路径与用户名），已接进 run_checks
  cache_probe.py        单次进程：登录或复用缓存后退出（跨进程取证用）
  cache_across_processes.py  两个独立进程证明 .auth 缓存跨进程复用
  three_runs.py         连续三次冷缓存跑 run_checks，写 three-runs.json
  capture_evidence.py   8 角色浏览器截图 + ac-states.log
  mini_states.py        两个会员的认证状态快照
tests/
  conftest.py           as_role / mini_member 夹具、AuthStore、storageState 缓存与重登
  test_roles_me.py      AC1：8 角色各一条用例
  test_cache_reuse.py   AC2：过期 token 自动重登；有效缓存复用；吊销后重登
  test_mini_member.py   AC4：未认证/已认证会员的认证状态
  test_env_isolation.py 测试环境专用接口在 prod 环境 404
  test_repo_hygiene.py  AC3：.auth/ 进 .gitignore、仓库内无 Bearer 长串
  test_log_masking.py   token 只打印前 6 位（且不输出长度）
  test_evidence_matrix.py 生成 docs/checks/role-matrix.json
mini/
  src/session.ts        小程序端夹具：loginMiniMember / createMiniApi / maskToken
  tests/fixture.test.ts 小程序端夹具自测（node --test）
docs/checks/            测试日志与机器可读证据（本仓库内实际产出）
```

## 4. 夹具怎么用

```python
def test_example(as_role, mini_member):
    session = as_role("sales_rep_a")      # BrowserContext + httpx.Client
    assert session.api_me()["role"] == "sales_rep_a"
    page = session.new_page()             # 已带登录态
    page.goto(session.base_url + "/")

    member = mini_member(certified=False)
    assert member.certification()["certified"] is False
```

`as_role(role)` 返回的 `AuthSession` 上有：

| 成员 | 含义 |
| --- | --- |
| `context` | Playwright `BrowserContext`，已注入 `storageState` |
| `client` | `httpx.Client`，`Authorization` 头带 Bearer token |
| `token` / `preview` | 原始 token / 只含前 6 位的预览（前缀 + `...`，不含长度） |
| `storage_state_path` | `.auth/<role>.json` |
| `source` | `cache` 或 `login:<原因>`，用例可断言走了哪条路 |
| `api_me()` / `request()` | 便捷方法；`request()` 遇 401 会自动重登一次 |

### 缓存与过期规则

1. `.auth/<role>.json` 存在、`origin` 与当前桩地址一致、且 `exp` 距今 > 30 秒 → 直接复用，不登录。
2. 文件不存在 / token 解不开 / `origin` 不一致 / `exp` 已过或不足 30 秒 → **先登录再交付**，用例拿不到死 token。
3. 服务端 401（例如会话被吊销）→ `request()` 就地重登一次并重试，`.auth/` 同步刷新。

### 新增角色（三步）

1. `app/seed.py`：往 `ACCOUNT_SEEDS` 里加一条 `AccountSeed(id, username, role, display_name, site_id, scopes)`。
2. `tests/conftest.py`：把角色名加进 `ROLES` 元组。
3. `tests/test_roles_me.py`：往 `role_under_test` 的参数列表里加同一个名字（一条用例即可覆盖）。

不需要改登录流程：桩后端按 `role` 查种子数据签发 token，夹具按 `role` 拼 `.auth/<role>.json`。

## 5. 小程序端夹具

```ts
import { loginMiniMember, createMiniApi } from "./mini/src/session";

const session = await loginMiniMember({ baseUrl, certified: false });
const body = await createMiniApi(session).certification();
// body.certified === false
```

它只调 `POST /api/mini/auth/exchange`（测试环境专用），**不调 `wx.login`**，也不接受任何微信授权码；
`mini/tests/pattern.test.ts` 会静态检查这一点（源码出现 `wx.login` 即失败）。

## 6. 与相邻工单的对接点（mock 位置）

| 本单夹具 | 现在指向 | 真实系统接入位置 |
| --- | --- | --- |
| `POST /api/auth/login` | `app/main.py` 桩实现 | S2-IAM 账号密码登录（返回同一组字段：`token`/`expires_at`/`role`/`org_id`/`site_id`） |
| `GET /api/me` | 同上 | S2-IAM 的当前用户接口；夹具只依赖 `role`、`account_id`、`org_id`、`site_id` 四个字段 |
| `POST /api/auth/logout` | 同上 | S2-IAM 会话吊销 |
| `POST /api/mini/auth/exchange` | 桩里仅在 `MS_ENV=test` 存在 | 小程序端会员登录服务；生产构建必须**不注册**该路由（`tests/test_env_isolation.py` 用 `MS_ENV=prod` 进程验证 404） |
| `GET /api/mini/member/certification` | 同上 | 会员认证状态服务；夹具依赖 `certified`、`status`、`verified_at` |
| `POST /api/test/tokens` | 桩里仅在 `MS_ENV=test` 存在 | 无生产对应物；只为 AC2 造「已过期的真签名 token」 |

接入真实后端时只改 `tests/conftest.py` 里的 `AuthStore._post()` 与两个路径常量，用例与断言不用动。

相邻工单的 mock 对接点（本单只提供夹具与桩，不实现相邻工单的业务）：

- 前端工单要“以某角色登录后打开页面”时，直接用 `as_role("<role>")` 拿 `context`/`new_page()`，无需自己写登录。
- 小程序工单要“以未认证/已认证会员身份”时，用 `mini_member(certified=False/True)`，它的 token 由 `POST /api/mini/auth/exchange` 换得。
- 任何工单需要“换一个后端地址”时，只改 `scripts/run_stub.py` 的启动方式或 `AuthStore._post()` 的目标常量，夹具契约不变。

## 7. 证据

`python scripts/run_checks.py` 会在 `docs/checks/` 下生成；另有三个可单独运行的取证脚本：
`scripts/cache_across_processes.py`（跨进程缓存复用）、`scripts/three_runs.py`（连续三次冷缓存）、
`scripts/capture_evidence.py` + `scripts/mini_states.py`（截图与状态快照）。

| 文件 | 内容 |
| --- | --- |
| `pytest.log` | 全量 pytest 输出（含每条用例名与结果） |
| `mini-node-test.log` | 小程序端 `node --test` 输出 |
| `role-matrix.json` / `role-assertions.log` | 8 角色 + 2 会员的期望/实测角色、token 前缀、缓存来源 |
| `stub-test.log` / `stub-prod.log` | 两个桩后端进程日志（含 token 预览，仅 6 位） |
| `summary.json` | 一次完整运行的三段退出码与时间戳 |
| `three-runs.json` / `run-1..3.log` | 连续三次冷缓存全量运行的逐次日志与退出码（run-1..3 均为 exit 0） |
| `cache-across-processes.log` | 缓存跨进程复用证明：run1 是 `source=login`、run2 是 `source=cache`，且 run2 的 `login_count=0` |
| `ac-states.log` / `mini-member-states.log` | 8 角色 + 2 会员的实测状态快照 |
| `screenshots/role-*.png` | 8 个角色的浏览器上下文渲染截图（每个上下文都从 `.auth/<role>.json` 复原） |
| `ac3-bearer-scan.log` | AC3 的仓库扫描结果：`bearer_literal_hits=0`、`credential_hits=0`、`auth_dir_in_gitignore=true` |

## 8. 已知限制

- 桩后端是进程内的虚构实现，不连数据库；它验证的是「夹具契约」，不是业务规则。
- `.auth/` 里的 token 是桩后端用进程级随机密钥签的，进程重启后旧缓存必然失效并触发一次重登，这是预期行为。
- 小程序端夹具只覆盖登录换 session 与认证状态读取；小程序页面渲染、组件交互不在本单范围。
- 浏览器侧能力（storageState 复原、页面渲染截图）在本机 Playwright/Chromium 上真跑通过；无浏览器的机器上 pytest 会对浏览器相关断言跳过而不是伪造通过。
- `docs/checks/` 下的日志是取证产物，其中的 token 一律只出现前 6 位（`eyJleH...`，不含长度），完整 token 从未落盘。
- AC3 的文件扫描优先用 `git ls-files`；下载匿名 tar.gz 的审核者没有 `.git`，此时自动退化为目录遍历（跳过 `.git/node_modules/__pycache__/.pytest_cache/.auth`），扫描结论不依赖是否有 git 元数据。
- 桩进程启动时写的 `docs/checks/*.ready.json` 握手快照只含 `127.0.0.1` 上的临时端口与进程号（不含 token 或密钥），且已被 `.gitignore` 排除，不会进入仓库；`python scripts/run_checks.py` 在本地重跑后会重新生成。