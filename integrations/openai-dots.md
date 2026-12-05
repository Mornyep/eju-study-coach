# 接入 OpenAI Dots

OpenAI Dots 是 OpenAI 的常驻 agent（2026-09-29 在 DevDay 发布，先从企业试点开始）。据报道，每个 dot 有自己的云电脑和浏览器，可以给它长期目标，也可以在它的 Scheduled 页安排定时任务。空闲时的主动调研对已连接的工具是只读的。

接上之后，它每天按你的学习记录提醒今天先做哪一件事。带学还是在学习会话里进行。提醒方要遵守的规则见[主动提醒](../references/proactive-reminders.md)。

## 怎么接

1. **让它认识这个 skill（可选，但推荐）**：没有核实 Dots 是否能加载 skill 压缩包。可以把 `SKILL.md` 和 `references/proactive-reminders.md` 的内容作为资料交给它。
2. **把学习记录交给它**：聊天模式用教练给的「完整交接」记录块；Core 模式在安装目录运行 `python3 launch.py export-record "/新文件.md"` 得到一份。交之前要知道：这份记录会进入这家工具的模型和存储。
3. **建每日任务**：据报道在 dot 的资料页有 Scheduled 标签页，可以在那里新建每天运行的任务；也可以直接对它说“每天早上 8 点做这件事”。内容用[任务说明](reminder-prompt.md)里那一段，把时间、分钟数和“记录放在哪”改成你的。
4. **学完更新记录**：每次学完把新的记录交给它，否则它一直按旧的提醒。

## 本机 Core

它在云端运行，够不着你电脑上的 Core。本仓库的 Core 只提供本机 STDIO 连接，没有也不打算提供公网入口；不要为了接它而把资料库或 Core 暴露到网上。

## 核对情况

本页依据的是下面列出的公开报道和文档（2026-12-06 查阅），**没有在这个产品里实际跑过**。菜单名称和功能可能已经变化；和你看到的不一样时，以产品自己的说明为准，也欢迎提 PR 更正。

来源：

- [OpenAI：Introducing Dots](https://openai.com/index/introducing-dots/)
- [TechCrunch：Dots 的由来](https://techcrunch.com/2026/10/26/how-openai-turned-its-coding-tools-into-dots-an-always-on-personal-assistant/)
- [DataCamp：OpenAI Dots 介绍](https://www.datacamp.com/blog/openai-dots)
