# Third-party notices

本仓库的代码为原创胶水层（客户端、找人、语音管线、监控过滤、MCP 服务）。
以下第三方组件不在本仓库内分发，使用时请从原仓库获取并遵守其授权：

## WeChat hook（发送接口）

- 参考实现：https://github.com/epsilonH-eps/dsh-tts-bridge-wechatagent-bridge （MIT）
- 底层蓝本：https://github.com/aixed/WeChat-Hook （授权以其仓库为准）
- 本项目仅通过本机 HTTP 接口与之通信，不包含、不重新授权其代码。

## silk_v3_encoder

- 来源：https://github.com/kn007/silk-v3-decoder
- 用途：把 24kHz 单声道 PCM 编码为微信兼容的 SILK v3（`-tencent`）。
- 本仓库不打包该二进制。

## ffmpeg

- 来源：https://ffmpeg.org （LGPL/GPL，取决于构建）
- 用途：音频重采样、图片转 GIF。以外部命令方式调用。
