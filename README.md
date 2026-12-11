<p align="center">
  <img src="logo.png" width="160" alt="后巷生宵 Logo">
</p>

<h1 align="center">后巷生宵 · astrbot_plugin_qqcleanhelper</h1>

<p align="center">
  基于 AstrBot + OneBot v11（aiocqhttp）的群成员活跃度筛查与快速清理插件
</p>

<p align="center">
  <img alt="version" src="https://img.shields.io/badge/version-2.0.2-8b5cf6">
  <img alt="author" src="https://img.shields.io/badge/author-folkskill-0ea5e9">
  <img alt="platform" src="https://img.shields.io/badge/platform-aiocqhttp-22c55e">
</p>

---

## 简介

**后巷生宵** 是一个面向 QQ 群管理员的群成员管理插件。它会读取群成员列表，按照「群等级 + 最后发言时间」筛选出不活跃成员，支持仅列出名单或直接批量踢出，适合清理长期潜水的“后巷垃圾”。

> 插件名与命令均取自《边狱公司》中“后巷深宵”的意象，输出文案也带有相应风格。

## 功能特性

- 🔍 **活跃度筛查**：按“超过 N 天未发言”筛选不活跃成员。
- 🏷️ **等级过滤**：支持单个等级、等级区间（如 `1-3`）或所有等级（`-1`）。
- 📋 **两种模式**：
  - `列出名单`：只清点、不踢人（安全预览）。
  - `立刻抹杀`：发现即踢出（需要管理员权限）。
- 📦 **大名单合并转发**：名单以合并转发消息发送，每 50 人一节，避免刷屏。
- 🔁 **分批轮询**：每轮检查指定人数，防止一次性请求过大。
- 🌊 **流输出**：可选逐轮实时汇报，或扫描结束后统一发送总结。
- 🛡️ **危险操作拦截**：`立刻抹杀` 模式下天数 ≤ 0 时自动拒绝执行。
- 👮 **权限校验**：仅群管理员 / 群主可执行。

## 前置条件

1. 已部署可用的 [AstrBot](https://github.com/AstrBotDevs/AstrBot)。
2. 已接入 OneBot v11 实现（如 NapCat、LLOneBot 等），平台类型为 `aiocqhttp`。
3. OneBot 端已开启 **HTTP API**，默认地址为 `http://127.0.0.1:3002`。
4. 执行清扫的账号在目标群内拥有管理员权限。

## 安装

1. 将本插件目录放入 AstrBot 的插件目录：

   ```
   AstrBot/data/plugins/astrbot_plugin_qqcleanhelper
   ```

2. 确认目录结构至少包含：

   ```
   astrbot_plugin_qqcleanhelper/
   ├── main.py
   ├── __init__.py
   ├── metadata.yaml
   ├── config.yaml
   └── logo.png
   ```

3. 重启 AstrBot，或在 WebUI 的「插件管理」中重载本插件。

## 命令用法

```
/后巷生宵 [天数] [等级] [轮询大小] [列出名单|立刻抹杀] [流输出]
```

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `天数` | 超过多少天未发言视为不活跃，`0` 表示所有从未发言 / 久未发言者 | `7` |
| `等级` | 群等级筛选，支持 `1`、`1-3`、`-1`（所有等级） | `1` |
| `轮询大小` | 每轮检查的人数 | `100` |
| `模式` | `列出名单`（只汇报）或 `立刻抹杀`（踢出） | `列出名单` |
| `流输出` | 加在末尾则逐轮汇报；不加则扫描完后统一发送 | 关闭 |

### 示例

```text
# 查看帮助
/后巷生宵

# 排查 7 天未发言、等级 1 的成员（只列名单）
/后巷生宵 7 1 100 列出名单

# 排查 30 天未发言、等级 1-3 的成员，并直接踢出，逐轮汇报
/后巷生宵 30 1-3 50 立刻抹杀 流输出

# 排查 15 天未发言、所有等级的成员，每轮 80 人
/后巷生宵 15 -1 80 列出名单
```

## 输出说明

- **勘察模式**：扫描结束后发送完整不活跃名单与统计（共检查人数、发现数量等）。
- **清扫模式**：先发送名单，再执行批量踢出，最后给出“累计发现 / 累计清除”总结。
- **流输出**：每轮结束即时反馈该轮结果，适合成员数量较多的群。

## 配置

插件在初始化时读取以下配置项（未提供时使用默认值）：

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| `onebot_host` | OneBot HTTP API 主机 | `127.0.0.1` |
| `onebot_port` | OneBot HTTP API 端口 | `3002` |
| `default_days` | 默认未活跃天数 | `7` |
| `default_level` | 默认群等级 | `1` |
| `default_report_interval` | 默认每轮检查人数 | `100` |

> 说明：当前插件尚未提供 `_conf_schema.json`，因此 AstrBot WebUI 暂不会渲染可视化配置页。若需修改默认值，可在插件配置中补充上述字段，或直接调整 `main.py` 中的默认参数。

## 目录结构

```
astrbot_plugin_qqcleanhelper/
├── main.py          # 插件主体：命令、筛选、踢人逻辑
├── __init__.py      # 插件入口与版本信息
├── metadata.yaml    # 插件元数据（名称、版本、描述等）
├── config.yaml      # 示例配置
├── logo.png         # 插件图标
├── README.md        # 本文档
└── LICENSE
```

## 许可证

本项目基于 [LICENSE](LICENSE) 中声明的许可证开源。

---

<p align="center">
  <img src="logo.png" width="48" alt="后巷生宵">
  <br>
  <sub>后巷的垃圾，该清理了。</sub>
</p>
