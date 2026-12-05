# 接入 Meta Muse

Meta Muse 是 Meta 的常驻 agent（2026-09-08 发布，目前只在美国提供）。据报道，它围绕「目标」工作：你告诉它在准备什么，它在后台推进并主动来提醒；重要动作会先找你批准。评测提到它的第三方集成比较少，定期任务的入口当时还标着即将推出。

接上之后，它每天按你的学习记录提醒今天先做哪一件事。带学还是在学习会话里进行。提醒方要遵守的规则见[主动提醒](../references/proactive-reminders.md)。

## 怎么接

1. **让它认识这个 skill（可选，但推荐）**：公开资料里没有提到 Muse 能加载 skill 或上传说明文件。把[任务说明](reminder-prompt.md)直接发给它即可。
2. **把学习记录交给它**：聊天模式用教练给的「完整交接」记录块；Core 模式在安装目录运行 `python3 launch.py export-record "/新文件.md"` 得到一份。交之前要知道：这份记录会进入这家工具的模型和存储。
3. **建每日任务**：把备考设成它的一个目标，并在对话里明确“每天早上 8 点按下面的说明提醒我一次”。如果它已经有定期任务的入口，就在那里建。内容用[任务说明](reminder-prompt.md)里那一段，把时间、分钟数和“记录放在哪”改成你的。
4. **学完更新记录**：每次学完把新的记录交给它，否则它一直按旧的提醒。

## 本机 Core

它在云端运行，够不着你电脑上的 Core。本仓库的 Core 只提供本机 STDIO 连接，没有也不打算提供公网入口；不要为了接它而把资料库或 Core 暴露到网上。

## 核对情况

本页依据的是下面列出的公开报道和文档（2026-12-06 查阅），**没有在这个产品里实际跑过**。菜单名称和功能可能已经变化；和你看到的不一样时，以产品自己的说明为准，也欢迎提 PR 更正。

来源：

- [Meta：Introducing Muse](https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/amp/)
- [MindStudio：Meta Muse 评测](https://www.mindstudio.ai/blog/meta-muse-ai-agent)
- [Built In：What Is Meta Muse](https://builtin.com/articles/meta-muse)
