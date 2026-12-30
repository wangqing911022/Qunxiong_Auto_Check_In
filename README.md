# 🎁 群雄盒子自动签到

通过 GitHub Actions 自动领取群雄盒子（`com.qfgame.boxapp`）的每日福利，支持单账号和多账号：

- 每日福利「专属礼包」中的**免费礼包**（达人虎符 x20）
- 每日福利「每日签到」
- 满足条件时自动领取**累计 15 天奖励**（50 虎符）与**全勤签到奖励**（100 虎符）

> 本项目仅做每日免费福利领取，**不会**执行「一元领取」、补签（消耗 200 通宝）或抽奖等付费/消费操作。

## 🚀 功能

- 北京时间每天约 **09:07** 执行签到，**13:07** 进行失败兜底。
- 支持自动续期：在 `QXBOX_ACCOUNT` 中配置 `account` 与 `password`（即 App 本地 `accountKey` / `passWordKey`）后，优先使用现有 ST 签到；只有 ST 失效时才调用 `AppAutoLogin.ashx` 自动登录并重试失败任务，登录成功后把新 ST 写回 Secret，正常运行时不会频繁轮换会话；同时兼容只有 `st` 的旧配置。
- 当天所有账号成功后写入日期缓存，第二次任务自动跳过。
- 多账号逐个执行；某个账号或某项任务失败不会阻断其他账号/任务。
- 任何账号失败时工作流返回失败，并保留当天第二次重试机会。
- 请求网络异常和 5xx 自动重试（最多 3 次）；重复领取/重复签到会按已处理跳过。
- 每月在独立的 `heartbeat` 分支生成保活提交，不污染 `main` 历史。
- 内置单元测试，提交/PR 自动运行 CI。

## 📋 使用方法

### 1. Fork 并启用 Actions

Fork 本仓库后进入 **Actions** 页面。如果 GitHub 显示工作流尚未启用，请点击 **I understand my workflows, go ahead and enable them**。

工作流已经声明所需的最小权限：签到工作流仅使用 `contents: read`，保活工作流使用 `contents: write`。通常不需要手动把整个仓库的 Workflow permissions 改成读写权限；如果组织策略禁止保活分支写入，请联系组织管理员调整。

### 2. 获取账号参数

群雄盒子的登录凭据保存在 App 的本地配置 `FlutterSharedPreferences.xml` 中：`flutter.loginUserDataKey` 包含 `userid`、`unicodebase64username`、`base64st`，`flutter.accountKey` 与 `flutter.passWordKey` 用于自动登录续期。推荐直接从 **MuMu 模拟器（已开启 Root）** 提取。

#### 方法一：一键提取脚本（推荐）

适合已经在本机 MuMu 模拟器里登录了群雄盒子的情况，无需手动抓包。

前置条件：

1. MuMu 模拟器中已安装并**登录群雄盒子**。
2. MuMu 设置中已开启 **Root 权限** 和 **ADB 调试**。

在仓库根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\extract_account.ps1 -Copy
```

脚本会自动寻找 MuMu 的 `adb.exe`，连接模拟器（默认探测 `127.0.0.1:7555`、`16384` 等端口），切换到 root 读取群雄盒子的 SharedPreferences，并在终端输出一行可直接粘贴的配置，同时复制到剪贴板。输出形如：

```text
account=张三; password=32位hex; user=张三; srv_id=30010; uid=96812221; userName=...; st=...;
```

其中 `password` 来自 App 的 `passWordKey`，不是登录页面输入的明文密码，但属于等价敏感凭据，同样只应放入 GitHub Actions Secret。

如果你的模拟器 ADB 端口比较特殊，可以手动指定：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\extract_account.ps1 -Address 127.0.0.1:7555 -Copy
```

也可以手动指定 `adb.exe` 路径：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\extract_account.ps1 -AdbPath "D:\Software1\MuMu\MuMuPlayer\nx_device\15.0\shell\adb.exe" -Copy
```

#### 方法二：ProxyPin 手动抓包

模拟器中已安装 ProxyPin 时，也可以抓包获取参数：

1. 打开 ProxyPin，安装 HTTPS 抓包证书；如 HTTP 无法解密，可将 ProxyPin CA 安装为 Android **系统证书**（需要 Root）。
2. 开始抓包，打开群雄盒子，进入 **每日福利**：
   - 在「专属礼包」页点击一次「免费领取」（若已领取可忽略）；
   - 在「每日签到」页点击一次「签到」。
3. 回到 ProxyPin，查找以下请求：
   - 领取免费礼包：`api.qxhz.7fgame.com:8380/APPMobileQFInterface/?command=dailyhb&uid=...&userName=...&srv_id=30010&ST=...`
   - 每日签到：`https://hd.7fgame.com/4018/H5Sign/GetUserSignData?srv_id=30010&st=...`
4. 从请求 URL 中整理出 `uid`、`userName`（即 `unicodebase64username`）、`st`（即 `base64st`）。`srv_id` 默认为 `30010`。

手动拼装成一行：

```text
user=张三; srv_id=30010; uid=96812221; userName=...; st=...;
```

> `st`、`ST`、`uid`、`userName`、`account`、`password` 都属于敏感账号凭据（其中 `password` 为凭据等价密钥）。**不要**提交到代码、Issue 或公开截图中，只应保存到自己仓库的 GitHub Actions Secret `QXBOX_ACCOUNT`。如果怀疑凭据已泄露，请在 App 内重新登录并更新 Secret。

### 3. 配置 GitHub Secret

进入 Fork 仓库的 **Settings → Secrets and variables → Actions → New repository secret**：

- Name：`QXBOX_ACCOUNT`
- Secret：粘贴上一步得到的账号配置

再添加一个用于写回新 ST 的 Secret：

- Name：`QXBOX_PAT`
- Secret：一个有权限更新本仓库 Actions Secrets 的 GitHub PAT
  - 推荐创建 **Fine-grained personal access token**：仅授权本仓库，仓库权限中开启 **Secrets: Read and write**（如果页面没有该权限项，可改用 classic PAT 并勾选 `repo`）。
  - 该 PAT 仅用于脚本把刷新后的 `QXBOX_ACCOUNT` 写回 Secret，必须只保存在 Actions Secret 中，不要写入代码、日志或聊天。

单账号示例（推荐，自动续期）：

```text
account=张三; password=32位hex; user=张三; srv_id=30010; uid=96812221; userName=...; st=...;
```

如果只想使用传统 ST 模式，至少需要提供 `uid`、`userName`、`st`（可选 `user`、`srv_id`）：

```text
user=张三; srv_id=30010; uid=96812221; userName=...; st=...;
```

多账号可以用换行分隔：

```text
account=账号一; password=32位hex; user=账号一; srv_id=30010; uid=...; userName=...; st=...;
account=账号二; password=32位hex; user=账号二; srv_id=30010; uid=...; userName=...; st=...;
```

也可以使用 `&&` 分隔：

```text
account=账号一; password=32位hex; user=账号一; srv_id=30010; uid=...; userName=...; st=...; && account=账号二; password=32位hex; user=账号二; srv_id=30010; uid=...; userName=...; st=...;
```

字段说明（兼容常见别名）：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `account` | 自动续期时必填 | 对应 `accountKey`，账号名（支持 `accountKey` 别名） |
| `password` | 自动续期时必填 | 对应 `passWordKey`，32 位 hex（支持 `passwordKey` 别名） |
| `uid` | 传统模式必填 | 用户 ID，对应 `userid`；自动续期时会用接口返回的新值更新 |
| `userName` | 传统模式必填 | 对应 `unicodebase64username`（保留原始 base64 值）；自动续期时会更新 |
| `st` | 传统模式必填 | 对应 `base64st`（ST / st 凭证）；自动续期时会更新 |
| `srv_id` | 否 | 区服 ID，默认 `30010` |
| `user` | 否 | 账号备注名，仅用于日志显示 |

只要同时提供 `account` 与 `password`，脚本会优先使用配置里的 `st` 直接签到；只有接口返回认证失败（专属礼包 `code=1100` 或提示“验证失败”、签到接口 `Code=-9`）时，才会自动登录一次并只重试失败的任务。自动登录成功后会把新的 `uid`、`userName`、`st` 写回 `QXBOX_ACCOUNT`（需要配置 `QXBOX_PAT`）；如果配置里缺少可用 `st`，则会先自动登录。只提供 `account` 或 `password` 其中一项会提示配置错误。

### 4. 手动测试

进入 **Actions → 群雄盒子每日签到 → Run workflow**。第一次运行会真实请求领取/签到接口；当天全部账号成功后，再次运行将显示“今日已全部签到成功，跳过重复执行”。

### 5. 本地运行（可选）

需要 Python 3.10+：

```powershell
python -m pip install -r requirements.txt
$env:QXBOX_ACCOUNT="account=张三; password=32位hex; user=张三; srv_id=30010;"
python checkIn_Qunxiong.py
```

也支持传统格式：`user=张三; srv_id=30010; uid=...; userName=...; st=...;`。

运行单元测试：

```powershell
python -m unittest discover -s tests -v
```

## 🔁 执行与重试逻辑

1. 工作流按北京时间生成当天的缓存键。
2. 如果缓存命中，签到相关步骤全部跳过。
3. 如果没有命中，逐个处理 `QXBOX_ACCOUNT` 中的账号：
   - 若配置了 `account` + `password` 但缺少可用的 `uid` / `userName` / `st`，先调用 `https://passport.7fgame.com/Handler/AppAutoLogin.ashx`（`LoginMode=1`）换取登录态；否则直接使用现有 `st` 执行任务；
   - 先领取「专属礼包」免费礼包（`command=dailyhb`）；
   - 再查询当日签到状态，未签到时提交签到（`H5UserSign`）；
   - 若本月累计签到已满 15 天且未领奖，领取累计奖励（`H5SignAward` type=1）；
   - 若已满足当月全勤且未领奖，领取全勤奖励（`H5SignAward` type=2）；
   - 任一任务收到明确的认证失败（专属礼包 `code=1100` / “验证失败”，H5 `Code=-9`）且配置了 `account` + `password` 时，自动登录一次并只重试失败的任务；随后把新的 `uid`、`userName`、`st` 写回 `QXBOX_ACCOUNT`。
4. 已领取或已签到的项目会正常跳过，不算失败。
5. 所有账号成功或已签到时，保存当天成功标记。
6. 任一账号配置错误、凭证失效或接口异常时，工作流失败且不保存标记，13:07 会再次尝试。

### 自动续期说明

- `account` / `password` 对应 App 的 `accountKey` / `passWordKey`；只有 ST 失效时才通过 HTTPS 调用 `AppAutoLogin.ashx`，无需验证码，也不依赖模拟器在线。
- 接口返回的新 ST 有效期为 `lefttime=500000` 秒（约 5 天 18 小时 53 分）。ST 有效期内直接复用，不会调用登录接口；过期或收到认证失败时才自动登录并重试。
- 登录成功后，脚本会通过 `QXBOX_PAT` 把新的 `uid`、`userName`、`st` 写回 `QXBOX_ACCOUNT`，下次运行可继续复用新 ST。若未配置 `QXBOX_PAT` 或写回失败，工作流仍会正常签到，但会在日志中给出警告，下次运行会重新自动登录。
- 每次自动登录都会替换该账号之前的会话，旧 ST 对专属礼包接口会失效。因此 ST 有效期内运行不会挤掉其他设备；自动登录触发时会挤掉其他设备一次，如果其他设备重新登录，Actions 保存的 ST 也可能失效并在下次运行时再次自动登录。同一账号无法长期保持多端同时在线。
- 账号密码修改后，App 内的 `passWordKey` 会变化，需要重新提取并更新 Secret。

## ❓ 常见问题

### 提示“未配置 QXBOX_ACCOUNT”

确认 Fork 仓库的 Actions Secret 名称是 `QXBOX_ACCOUNT`，并且已在签到工作流中引用。

### 提示“缺少必要参数：userName, st”

检查每个账号是否都包含 `uid`、`userName`、`st`，或者同时提供 `account` 与 `password` 启用自动登录。空行会自动忽略；字段之间用英文分号 `;` 分隔。

### 提示“验证失败”或“身份验证失败”

- 已配置 `account` + `password`：脚本会先用现有 ST，失败后自动登录一次并重试失败任务；若仍失败，通常是 `password` 已过期（例如修改过账号密码），请重新在模拟器登录后执行 `scripts/extract_account.ps1` 更新 Secret。
- 未配置自动登录：表示 `st` 已过期，请重新在模拟器中打开群雄盒子并确认仍处于登录状态，然后重新运行 `scripts/extract_account.ps1` 更新 `QXBOX_ACCOUNT`。

### 日志提示“未配置 QXBOX_PAT”或“写回 Secret 失败”

说明本次自动登录已经拿到新 ST，但没能保存回 GitHub Secret。检查 Actions Secret 中是否存在 `QXBOX_PAT`，以及该 PAT 是否仍有效、是否具有更新本仓库 Secrets 的权限。未写回不会导致本次签到失败，但下次运行可能需要再次自动登录。

### 已经签到过还能运行吗？

可以。脚本会先查询当天签到状态，若已签到则跳过；专属礼包已领取时会返回“今日已领取，跳过”。当天再次手动触发时，如果成功缓存已存在，签名任务本身也会跳过。

### 提示“系统繁忙，请稍后再试”

接口临时异常会让工作流失败，但不会写入当日成功缓存，13:07 的第二次任务会再次尝试；也可以手动重新触发。

### 定时任务没有准点运行

GitHub Actions 的计划任务可能延迟数分钟到数十分钟，平台高负载时也可能跳过某次调度；工作流还会加入最多 60 秒的随机延迟。定时分钟特意避开了整点（09:07 / 13:07）。

如果刚添加工作流后第一天没有自动运行，或某天确认没有生成运行记录：可以到 **Actions → 群雄盒子每日签到 → Run workflow** 手动补跑；也可以修改 workflow 中的 `cron` 分钟并提交，这会促使 GitHub 重新注册定时任务。

### 为什么不支持补签、一元领取或自动抽奖？

补签需要消耗 200 通宝，「一元领取」涉及支付，自动抽奖暂未纳入。本项目默认只做免费领取与签到，避免产生任何消费。

### 保活分支为什么每月被强制更新

`heartbeat` 是专门的孤儿分支，每月仅保留最新一条空提交，用于避免长期无活动的 Fork 被 GitHub 自动停用定时任务；它不会改动 `main`。

## ⚠️ 注意事项

- 本项目仅供学习交流，请勿用于非法用途。
- 接口参数可能随官方 App 更新而变化；出现集中失效时请先检查凭据是否需要重新获取。
- 频繁手动触发可能被服务限制，请谨慎操作。
- 本项目采用 MIT License。
