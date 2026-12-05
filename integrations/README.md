# 接入主动式 agent：每天提醒做哪一件事

常驻 agent 能按时间自己醒来、主动发消息。接上之后，它每天看一眼你的学习记录，告诉你今天先做哪一件事。它只提醒，不带学、不记作答。

| 工具 | 接入说明 | 状态 |
|---|---|---|
| Claude Duet | [claude-duet.md](claude-duet.md) | 按公开资料写成，未实测 |
| OpenAI Dots | [openai-dots.md](openai-dots.md) | 按公开资料写成，未实测 |
| Meta Muse | [meta-muse.md](meta-muse.md) | 按公开资料写成，未实测 |
| Grok Bot | [grok-bot.md](grok-bot.md) | 按公开资料写成，未实测 |
| 本机的定时任务 | 见下文 | 简报命令有自动测试 |

四家都是云端 agent，接法相同：把[任务说明](reminder-prompt.md)设成每日任务，再把学习记录交给它。差别只在各家的菜单在哪。别的能定时运行的工具也可以照这个接。

## 本机的定时任务

如果你的 AI 工具能在自己电脑上定时运行，并且装了 Core，就不用来回交记录：

```sh
python3 "/安装目录/launch.py" brief
```

它只读，不建会话，输出今天的简报数据（待复盘的题、等着改的记述、上次留的下一步）。让定时任务运行它，再按[提醒规则](../references/proactive-reminders.md)写成一条提醒。

只有学习状态文件、没有 Core 时：

```sh
python3 scripts/eju_today.py 学习状态.json --minutes 20
```

## 不用 agent 的办法

`scripts/eju_study_export.py ics` 能把回炉日期和考试日导出成日历文件，放进手机日历。它只有日期，不会告诉你做哪道题。
