# wechat-agent-bridge-TVIF · 微信智能体四通道

**TVIF = Text · Voice · Image · File**

**文本 · 语音 · 图片 · 文件 —— 让你的 AI 智能体用你自己的微信号，像真人一样发消息。**

| 通道 | 效果 |
|---|---|
| 💬 文本 | 按名字找人主动发，重名报错绝不发错 |
| 🎙️ 语音 | TTS 合成后发**原生语音条**，不是音频文件 |
| 🖼️ 图片 | 以图片形式显示，不是文件附件 |
| 📎 文件 | 任意本地文件，目录白名单防误发 |

不是机器人账号。消息从你本人账号发出，对方看不出区别。智能体可以按名字找人，主动发文本、原生语音条、文件、图片；附带会话过滤器（`monitor_filter`），帮你在接入消息源时只保留真人好友私聊，自动过滤群聊、公众号与推广号。

## 为什么做这个

市面上的微信智能体项目分两类：一类是 iLink 机器人账号（别人加机器人聊天，机器人回话，不是你的号）；另一类是 hook 工具（能发，但缺少智能体工作流封装）。这个项目把核心能力接起来：

- **自己的号代发**：文本 / 原生语音条 / 文件 / 图片（sticker 通道，以图片形式显示）四种全通
- **按名字找人**：别名 → 精确名 → 拼音首字母 → 唯一子串；重名直接报错，绝不猜，宁可不发也不发错人
- **语音是说出来的**：智能体生成回复 → 你配置的 TTS 合成 → 转 SILK → 原生语音条；音色由你配置的 TTS 决定
- **消息源过滤**：提供 `monitor_filter` 纯逻辑过滤器，接入你的消息监听源后只保留真人私聊，屏蔽群聊与服务号
- **不抢窗口**：全程走本机 HTTP 接口，不点界面、不弹窗，你正常用电脑它正常发消息
- **MCP 工具**：自带零依赖 MCP stdio 服务，Claude Code、Codex、OpenCode 等智能体直接接

## 架构

```
AI 智能体 (MCP / CLI)
        │
        ▼
wechat-agent-bridge-TVIF（本项目：找人、语音管线、监控过滤、MCP）
        │  http://127.0.0.1:30001  Bearer token
        ▼
本地 hook（第三方开源，见下）──注入──▶ 微信 PC 客户端（你自己的号）
```

本项目**不包含 hook 本身**。hook 是第三方开源项目，负责把发送接口暴露在本机；本项目是它之上的智能体胶水层。hook 的获取、版本匹配和目录布局见 [docs/setup-hook.md](docs/setup-hook.md)。

## 快速开始（3 步）

> **微信版本声明**：参考 hook 锁定的微信 PC 版本为 **4.1.10.27**，其他版本发送接口会返回 409、无法使用。该版本较旧，部分账号登录时可能被微信提示“版本过低”而无法登录；**本项目不提供、也不包含任何跳过低版本校验的工具或方法**。如果你的账号在该版本上登不上，请不要强行使用，等 hook 支持更新的微信版本，或改用其他方案。关闭微信自动更新可防止版本被升走导致 hook 失效。

**第 1 步：装 hook 并登录微信**（一次性，约 5 分钟）
按 [docs/setup-hook.md](docs/setup-hook.md) 把 hook 放进微信 4.1.10.27 目录，启动微信并登录。hook 会在本机 `127.0.0.1:30001` 提供发送接口，并生成一个 64 位 token。

**第 2 步：装本项目并自检**

```powershell
pip install -e .
$env:WECHAT_HOOK_TOKEN = "<你的64位token>"
wechat-agent-bridge init     # 生成 contacts.json / aliases.json 模板
wechat-agent-bridge doctor   # 自检：token、联系人、hook、微信登录状态
```

把 `contacts.json` 改成你自己的联系人：
`[{"username":"wxid_xxx","displayName":"张三","initials":"zs"}]`
（`initials` 为拼音首字母，可选；也可以直接把目标写成 wxid，跳过找人。
本项目不提供联系人导出工具。）`doctor` 全部 OK 就能发文本和文件。

**第 3 步：发消息 / 接智能体**

```powershell
wechat-agent-bridge text 张三 你好，这是智能体发的
wechat-agent-bridge file 张三 .\report.pdf
wechat-agent-bridge-mcp   # MCP 服务：health / text / file / image / voice 五个工具
```

MCP 配置示例（Claude Code / Codex / OpenCode 通用形态）：

```json
{"mcpServers": {"wechat": {
  "command": "wechat-agent-bridge-mcp",
  "env": {"WECHAT_HOOK_TOKEN": "<你的64位token>",
          "WECHAT_MCP_ALLOW_TARGETS": "张三,李四"}}}}
```

### 可选：语音和图片

发语音/图片额外需要 `ffmpeg`；发语音还需要 `silk_v3_encoder` 和任意 TTS 命令
（文本从 stdin 传入，`{out}` 是输出音频路径）。`doctor` 会告诉你缺哪个。

```powershell
$env:TTS_COMMAND = '["your-tts", "--output", "{out}"]'
$env:SILK_ENCODER = "C:\path\to\silk_v3_encoder.exe"
wechat-agent-bridge voice 张三 这条是语音
wechat-agent-bridge image 张三 .\cat.png
```

## 安全与边界

- **仅供个人账号自用，非商业用途。** 这不是腾讯官方接口，自动化操作微信有风控甚至封号风险，后果自负。
- **禁止群发、营销、骚扰。** 找人逻辑故意做成“重名就报错”，防止误发。
- **防提示词注入与越权隔离（推荐配置）：**
  - 客户端默认强制校验 `WECHAT_HOOK_URL` 必须为本机回环地址（`127.0.0.1` / `localhost`），防止 64 位 token 泄露。
  - 发送文件默认限制在当前工作目录与系统临时目录内，可通过 `WECHAT_ALLOWED_SEND_DIRS` 显式收窄允许外发的目录，防止大模型被诱导发送敏感文件。
  - 接入 MCP 时，建议配置 `WECHAT_MCP_ALLOW_TARGETS="张三,李四"` 锁定允许 Agent 主动联系的联系人白名单。
- **严防隐私泄露：** `contacts.json`、`aliases.json` 与 `WECHAT_HOOK_TOKEN` 含个人社交关系与鉴权凭据，切勿提交到公开仓库。
- **异常止损：** 微信升级可能让 hook 失效；失效时先查 `health` 接口，不要反复重试发送。

## 第三方组件

见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。hook 与 SILK 编码器均为第三方开源项目，本仓库不打包它们的二进制。

## License

MIT
