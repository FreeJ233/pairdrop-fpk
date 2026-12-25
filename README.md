# PairDrop FPK for fnOS

把 [PairDrop](https://github.com/schlagmichdoch/PairDrop)（网页版局域网文件互传工具，类似 AirDrop / Snapdrop）打包成飞牛 fnOS 可安装的 `.fpk` 应用包。

> 说明：飞牛 fnOS 的应用包格式是 **`.fpk`**（不是 `.ipk`）。本仓库基于上游官方源码 release + 官方 Node.js Linux 运行时打包，不重新编译源码，构建快、可复现；同时产出 **arm（OECT 等 ARM64 设备）** 和 **x86（x86_64 设备）** 两个包。

## 测试状态

| 设备 / 架构 | fnOS 版本 | 状态 |
| --- | --- | --- |
| OECT（RK3566，arm64） | 1.2.1202 | ✅ **已实测**：`appcenter-cli install-fpk` 安装、启动、`http://<NAS_IP>:3000` 页面访问、`/config` 接口、WebSocket 信令连接、停止/重新启动均正常 |
| 其它 ARM64 设备 | - | ⚠️ 未测试，需自行测试 |
| x86_64 设备 | - | ⚠️ 未测试，仅按同一流程打包，需自行测试 |

## 特性与前置条件

- PairDrop 只是一个 Node.js Web 服务，**不需要 root / eBPF**，`fpk/config/privilege` 设置为 `run-as: package`，以独立的 `pairdrop` 低权限用户运行。
- 内置官方 **Node.js v24.24.0** Linux 运行时（arm64 / x64 各一份），不依赖 fnOS 系统里的 Node.js；官方 Node 二进制需要 glibc ≥ 2.28（fnOS 1.2.1202 为 Debian 12 / glibc 2.36）。
- 默认 Web 端口：`3000`（与 fnOS 管理端口 5666/5667 不冲突）。
- PairDrop 生产依赖全部是纯 JS，无原生模块，arm/x86 共用同一份 `node_modules`。
- 文件传输通过 **WebRTC 在设备之间点对点直连**，不经过 NAS 存储，NAS 只负责提供网页与 WebSocket 信令（同 daed 的端口 `2023` 不同，本包占用 `3000`）。

## 仓库结构

```text
.github/workflows/build-fpk.yml   # GitHub Actions：定时检测更新 + arm/x86 构建 + 更新日志 + Release
scripts/check_update.py           # 检测上游新版本（detect job）
scripts/update_changelog.py       # 生成 CHANGELOG 条目、release-notes.md 并回写 manifest（publish job）
scripts/build-fpk.sh              # 本地构建脚本（Linux / macOS / WSL）
CHANGELOG.md                      # 打包版本的更新日志（CI 自动追加）
fpk/
├── manifest                      # 应用清单（版本/平台/发布者在 CI 中自动填充）
├── ICON.PNG / ICON_256.PNG       # 应用图标（取自上游 logo）
├── config/privilege              # run-as: package
├── config/resource               # 最小资源声明
├── cmd/main                      # start / stop / status
├── cmd/install_init / install_callback / upgrade_callback ...
├── wizard/install / wizard/config # 安装与运行提示
└── app/
    ├── bin/node                  # 构建时注入官方 Node.js 运行时（不入库）
    ├── pairdrop/                 # 构建时注入的上游源码 + node_modules（不入库）
    ├── share/pairdrop.env.example # 可选配置文件示例
    └── ui/                       # 桌面入口与图标
```

## 自动检测上游更新

工作流 `.github/workflows/build-fpk.yml` 已内置定时任务，会自动跟随 PairDrop 上游发版：

- **触发时间**：每天 UTC 22:00（北京时间 06:00）自动检测 `schlagmichdoch/PairDrop` 的最新 Release。
- **检测**（`detect` job）：调用 `scripts/check_update.py` 读取上游最新 tag，与 `fpk/manifest` 当前 `version` 比较；
  - 有新版本 → 继续构建；无变化 → 本次直接跳过构建，什么都不做；
  - 同时确认上游对应 tag 的源码压缩包可下载（上游 Release 资产里只有 CLI 工具，服务端直接用源码 tag 构建）。
- **构建**（`build` job）：arm / x86 双架构分别执行 `scripts/build-fpk.sh`：下载上游源码 → `npm ci --omit=dev` → 下载对应架构的官方 Node.js → 拼装 fpk → `fnpack build`，产出 `pairdrop-arm-<版本>.fpk`、`pairdrop-x86-<版本>.fpk` 与 `.sha256`。
  - 构建脚本会自动把 `server/peer.js` 的 `import parser from "ua-parser-js";` 修正为具名导入 `import { UAParser as parser } from "ua-parser-js";`：`ua-parser-js` 2.x 的 ESM 入口只有具名导出，上游默认导入在 Node 24 下会报 `does not provide an export named 'default'`。上游改用具名导入后此替换自动不生效。
- **同步更新**（`publish` job）：
  1. 回写 `fpk/manifest` 的 `version`、`changelog`；
  2. 在 `CHANGELOG.md` 顶部追加该版本更新日志（含上游发布时间、上游 release 链接与更新说明）；
  3. 生成 `release-notes.md` 作为 Release 正文；
  4. 以 `github-actions[bot]` 身份自动提交到默认分支；
  5. 创建/更新 GitHub Release：标签 `v<版本>`，附上两个 `.fpk`、`.sha256` 与 `release-notes.md`。

手动触发（**Actions → Build PairDrop FPK for fnOS → Run workflow**）：

- `pairdrop_version` 留空：同定时任务，自动检测最新版本，只有检测到新版本才构建；
- `pairdrop_version` 填版本（如 `v1.11.5`）：强制用该版本重新构建；
- `create_release`：手动触发时是否发布 Release（默认勾选）。

推送 `v*` 标签或推送到 `main` 也会触发构建；标签推送会发布/更新对应 Release，普通 push 只产出 Actions Artifacts。

> 小提示：GitHub 会在仓库连续 60 天没有任何活动后暂停 `schedule` 定时工作流，向仓库推一次提交或手动 Run workflow 即可恢复。

## 手动构建

```bash
git init
git add .
git commit -m "init pairdrop fpk for fnOS"
git branch -M main
git remote add origin https://github.com/<你的用户名>/pairdrop-fpk.git
git push -u origin main
```

在 Linux / macOS / WSL 本地构建：

```bash
PAIRDROP_VERSION=v1.11.5 ./scripts/build-fpk.sh arm64
# 或 x86_64
PAIRDROP_VERSION=v1.11.5 ./scripts/build-fpk.sh x86_64
```

可选环境变量：`NODE_VERSION=v24.24.0` 指定内置 Node 版本；`FNPACK_KEY` / `FNPACK_CERT` 指定开发者证书路径（使用 fnpack 1.3.4 签名，否则用 1.2.3 出未签名包）。

Windows 上建议直接用 GitHub Actions；也可以下载 `fnpack-1.2.3-windows-amd64` 手动打包（本仓库的初始 1.11.5 包即用 Windows 版 fnpack 构建并在 OECT 上实测）。

## 安装与首次使用

1. 在 fnOS **应用中心 → 安装（本地安装）** 选择对应架构的 `.fpk`；也可以用命令行：

   ```bash
   sudo /usr/trim/bin/appcenter-cli install-fpk pairdrop-arm-1.11.5.fpk
   ```

2. 安装后在桌面打开 **PairDrop** 图标，或访问 `http://<NAS_IP>:3000`。
3. 在手机、平板、电脑等设备的浏览器里打开同一地址；同一局域网下的设备会自动出现在页面上，点击对方即可发送文件或文本（也可以输入配对码跨网络配对，或在页面里创建/加入房间）。
4. 日常启停可在应用中心操作；命令行也可用：

   ```bash
   /var/apps/pairdrop/cmd/main status
   /var/apps/pairdrop/cmd/main stop
   /var/apps/pairdrop/cmd/main start
   ```

## 下载地址

到本仓库的 **Releases** 页面下载对应架构的 `.fpk`（`pairdrop-arm-<版本>.fpk` 对应 OECT 等 ARM64 设备）。

## 配置与排错

- 配置目录：`/var/apps/pairdrop/etc`（即 `$TRIM_PKGETC`，对应 `/vol*/@appconf/pairdrop`），升级不丢配置。
- 可选配置：把 `/var/apps/pairdrop/etc/pairdrop.env.example` 复制为 `pairdrop.env` 后修改，重启应用生效。支持的环境变量：
  - `WS_FALLBACK=true`：WebRTC 连不上时回退到 WebSocket 中转（跨网络、复杂 NAT 场景建议打开）；
  - `RATE_LIMIT=true`：每 IP 每 5 分钟最多 1000 次请求；
  - `RTC_CONFIG=/var/apps/pairdrop/etc/rtc_config.json`：自定义 STUN/TURN（示例文件见上游 `rtc_config_example.json`）；
  - `DEBUG_MODE=true`、`IPV6_LOCALIZE=1..7` 等。
  - `PORT` 固定为 `3000`（与 manifest / 桌面入口一致），在 `pairdrop.env` 中设置无效。
- 运行日志：`/var/apps/pairdrop/var/info.log`（即 `$TRIM_PKGVAR/info.log`）；应用中心日志里也会显示同样的启动输出。
- 服务启动后可以用 `curl http://127.0.0.1:3000/config` 检查：正常会返回 `{"signalingServer":false,...}`。
- 若通过 `https://` 访问 fnOS 桌面，图标入口以新标签页打开 `http://<NAS_IP>:3000`，避免 iframe 混合内容被浏览器拦截。
- 如果页面能打开但设备互相看不到：确认两台设备在同一局域网/同一网段，浏览器允许 WebRTC；跨网络或公司网络限制 UDP 时，在 `pairdrop.env` 里打开 `WS_FALLBACK=true` 并重启应用；也可以使用页面里的配对码/房间功能。文件传输本身是设备间直连，NAS 只做信令，传输速度取决于两台设备的网络。
- 端口冲突或启动失败：先看 `info.log`；确认 3000 端口没有被别的程序占用（`ss -ltnp | grep 3000`）。

## 安装时提示「未经验证应用安全提示」怎么办

这是 fnOS 1.2.1202 对**未签名** `.fpk` 的正常安全确认（文案：「该安装文件缺少可信签名信息，无法确认来源和完整性」，应用中心日志会记录 `signatureStatus=unsigned` / `manual package installation authorized`），不是安装失败：点弹窗里的「同意」即可继续安装并正常使用。`appcenter-cli install-fpk` 则会输出 `Accepting package signature risk for local application [pairdrop]` 后继续。

想减少这个提示，可以给包签名（可选，不影响功能）：

1. 在飞牛开发者中心申请并激活开发者账号，用 OpenSSL 生成私钥和 CSR：

   ```bash
   openssl req -new -newkey rsa:2048 -nodes -keyout developer.key -out developer.csr -subj "/CN=fnOS Development/O=fnOS/OU=P1"
   ```

2. 在开发者中心上传 `developer.csr`，签发后下载 `developer.crt`。
3. 把两个文件转成 base64 单行文本，存到仓库 **Settings → Secrets → Actions**：
   - `FNPACK_KEY_B64`：`developer.key` 的 base64
   - `FNPACK_CERT_B64`：`developer.crt` 的 base64

   PowerShell 示例：

   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes('D:\signing\developer.key'))
   [Convert]::ToBase64String([IO.File]::ReadAllBytes('D:\signing\developer.crt'))
   ```

4. 工作流检测到两个 Secret 后会自动改用 fnpack 1.3.4 + `fnpack build --key --cert` 出签名包；没有配置时依旧走 fnpack 1.2.3 的无签名包。私钥只存在 Secrets 里，不要提交进仓库或放进 `.fpk`。

> 说明：未上架应用中心前，手动安装签名包仍可能看到「未知发布者」类提示，且签名校验需要 NAS 能联网；只有正式上架应用中心才会完全没有提示。

## 版本与许可

- 上游：`schlagmichdoch/PairDrop`（跟随上游 Release 版本，不自行维护源码，仅做一处 `ua-parser-js` 导入兼容修正）。
- 许可：PairDrop 为 GPL-3.0；内置 Node.js 为 MIT；详见上游仓库与包内 `LICENSE`。
