# 接入 Grok Bot

Grok Bot 是 xAI（SpaceXAI） 的常驻 agent（2026-08 开始早期测试）。据报道，每个 agent 有一台云电脑，可以登录应用和网站；定时和邮件触发的任务由 Grok Automations 负责，结果通过邮件、应用通知或运行记录送达。xAI 的文档把可复用的做法叫 skill，把定期运行的叫 routine。

接上之后，它每天按你的学习记录提醒今天先做哪一件事。带学还是在学习会话里进行。提醒方要遵守的规则见[主动提醒](../references/proactive-reminders.md)。

## 怎么接

1. **让它认识这个 skill（可选，但推荐）**：据第三方指南，skill 在 Bot 里创建或保存，在 Settings → Plugins → Yours 里启用。可以把 `SKILL.md` 和 `references/proactive-reminders.md` 的内容存成它的一个 skill。
2. **把学习记录交给它**：聊天模式用教练给的「完整交接」记录块；Core 模式在安装目录运行 `python3 launch.py export-record "/新文件.md"` 得到一份。交之前要知道：这份记录会进入这家工具的模型和存储。
3. **建每日任务**：在它的 automations 或 routine 里新建一项每天运行的任务，或直接对它说“每天早上 8 点做这件事”。内容用[任务说明](reminder-prompt.md)里那一段，把时间、分钟数和“记录放在哪”改成你的。
4. **学完更新记录**：每次学完把新的记录交给它，否则它一直按旧的提醒。

## 本机 Core

它在云端运行，够不着你电脑上的 Core。本仓库的 Core 只提供本机 STDIO 连接，没有也不打算提供公网入口；不要为了接它而把资料库或 Core 暴露到网上。

据第三方指南，Grok Bot 可以按网址添加远程 MCP 服务。这和本仓库的 Core 无关：Core 不是远程服务。

## 核对情况

本页依据的是下面列出的公开报道和文档（2026-12-06 查阅），**没有在这个产品里实际跑过**。菜单名称和功能可能已经变化；和你看到的不一样时，以产品自己的说明为准，也欢迎提 PR 更正。

来源：

- [xAI：Introducing Grok Bot](https://x.ai/news/introducing-grok-bot)
- [xAI 文档：Skills, routines and automations](https://docs.x.ai/grok-bot/skills-routines-and-automations)
- [xAI：Grok Automations](https://x.ai/news/grok-automations)
- [Composio：给 Grok Bot 加 MCP 服务](https://composio.dev/blog/how-to-add-mcp-servers-to-grok-bot)
