# Hook 安装说明（第三方组件）

本项目通过本机 HTTP 接口驱动微信。接口由第三方开源 hook 提供，
本仓库不包含 hook 的代码或二进制，请从原仓库获取并自行审查源码后再安装。

## 需要的 hook 能力

hook 需在本机 `127.0.0.1:30001` 暴露以下接口，并用 64 位 Bearer token 鉴权：

| 接口 | 说明 |
|---|---|
| `GET /WeChatAgent/health` | 返回登录账号与 nativeFileSend / nativeVoiceSend 能力 |
| `POST /SendTextMsg` | `{wxidorgid, msg}` |
| `POST /SendFileMsg` | `{wxidorgid, path, md5, size}`，文件 ≤ 50MB |
| `POST /SendVoiceMsg` | `{wxidorgid, path, duration}`，SILK 文件，时长毫秒 |
| `POST /SendStickerMsg` | `{wxidorgid, path, sticker:{md5, productid, len, type, width, height}}` |

发送请求还需带 `X-WeChatAgent-Account` 头，值与 health 返回的唯一
`databaseAccounts` 一致。本项目的 client 会自动处理。

参考实现（MIT，含原生语音发送路由）：
https://github.com/epsilonH-eps/dsh-tts-bridge-wechatagent-bridge
其底层蓝本为 https://github.com/aixed/WeChat-Hook 。
请以原仓库的说明为准核对协议与授权；上游部分代码的授权以其仓库为准，
本项目不对其重新授权。

## 版本匹配

hook 锁死特定微信 PC 版本（参考实现为 **4.1.10.27**）。版本不对时
health 能通但发送会返回 409。装之前先确认你的微信版本与 hook 匹配，
并关闭微信自动更新，防止升级后 hook 失效。

注意：4.1.10.27 是旧版本，部分账号登录时可能被微信提示“版本过低”
而无法登录。**本项目不提供、也不包含任何跳过低版本校验的工具或方法**，
README 与本文档也不会给出绕过校验的步骤。如果你的账号在该版本上
登不上，请停止使用本方案，等 hook 支持更新的微信版本。

## 暂存目录布局

出于安全，hook 只接受特定目录下的文件。参考实现要求：

```
<state>/files/outgoing/<文件sha256>/<文件名>     # 文件与语音(.silk)
<state>/stickers/outgoing/<图片md5>.gif          # sticker 图片
```

其中 `<state>` 的位置由 hook 按自身模块路径推导，请对照原仓库说明
确认后，把该目录设为环境变量 `WECHAT_STATE_ROOT`。本项目的 client
会自动把文件复制到正确位置并计算 md5/size。

## 新版微信的 hook 现状（2026-12 核查）

截至 2026 年 12 月，公开开源的 hook 仍全部锁定微信 4.1.10.27：
上游 aixed/WeChat-Hook 最新 release 仍对应 4.1.10.27；活跃维护的
分支（如 mengyunqwq/wechat-bot 的 wxhook）同样只适配 4.1.10.27。
市面上有适配 4.2.x 的闭源商业 hook（账号绑定、按年付费），
其接口与授权方式与本项目不兼容，本项目不将其作为依赖。
若将来出现支持新版微信的开源 hook，只要它暴露上表接口，
本项目的 client 无需改动即可使用。

## Token

自己生成 64 位随机字符串，写进 hook 的 token 文件，并通过环境变量
`WECHAT_HOOK_TOKEN` 传给本项目。不要把 token 写进代码、配置示例或 git。

## SILK 编码器

发原生语音条需要 `silk_v3_encoder`（`-tencent` 模式），
从 https://github.com/kn007/silk-v3-decoder 获取，
用环境变量 `SILK_ENCODER` 指向它。本仓库不打包该二进制。
