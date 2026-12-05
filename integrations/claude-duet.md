# 接入 Claude Duet

Claude Duet 是 Anthropic 的常驻 agent（2026-10-21 开放研究预览，面向美国 Pro 和 Max 订阅者的候补名单）。据报道，它会监看已连接的应用、每天早上发一份简报，并在自己的云电脑上持续工作；发送、花钱、签署和删除这类动作要你批准。

接上之后，它每天按你的学习记录提醒今天先做哪一件事。带学还是在学习会话里进行。提醒方要遵守的规则见[主动提醒](../references/proactive-reminders.md)。

## 怎么接

1. **让它认识这个 skill（可选，但推荐）**：在它支持上传或加载 skill 的地方，上传发布页的 `eju-study-coach-skill` 压缩包。这一步没有核实 Duet 是否支持，不支持就跳过，只用下面的任务说明。
2. **把学习记录交给它**：聊天模式用教练给的「完整交接」记录块；Core 模式在安装目录运行 `python3 launch.py export-record "/新文件.md"` 得到一份。交之前要知道：这份记录会进入这家工具的模型和存储。
3. **建每日任务**：在它的定时或晨间简报设置里新建一项每天运行的任务。内容用[任务说明](reminder-prompt.md)里那一段，把时间、分钟数和“记录放在哪”改成你的。
4. **学完更新记录**：每次学完把新的记录交给它，否则它一直按旧的提醒。

## 本机 Core

它在云端运行，够不着你电脑上的 Core。本仓库的 Core 只提供本机 STDIO 连接，没有也不打算提供公网入口；不要为了接它而把资料库或 Core 暴露到网上。

## 核对情况

本页依据的是下面列出的公开报道和文档（2026-12-06 查阅），**没有在这个产品里实际跑过**。菜单名称和功能可能已经变化；和你看到的不一样时，以产品自己的说明为准，也欢迎提 PR 更正。

来源：

- [9to5Google：Claude Duet 候补名单](https://9to5google.com/2026/10/21/claude-duet-anthropic-ai-agent-waitlist)
- [letsdatascience：研究预览说明](https://letsdatascience.com/news/anthropic-opens-claude-duet-research-preview-for-proactive-a-16522f5d)
- [i-scoop：功能概述](https://www.i-scoop.eu/claude-duet/)
