# Ning Skills

Ning 编写的 AI Agent 技能集，适合Codex、ClaudeCode、Pi 、Workbuddy、豆包工作等使用。


## skill介绍

### [ning-polish：润色和审校中文稿件](./ning-polish/SKILL.md)

文章有翻译腔、AI味、表达生硬，想写得更自然，又希望保留原意和作者语气时使用。适合订阅号文章、技术科普、技术分享、内容分享和课程稿；也可以按要求检查错别字、标点或对照英文原文。

> 用法提示词示例：用 ning-polish 帮我润色这篇技术分享。读者是开发者，保留专业术语和我的表达习惯，重点去掉翻译腔。

[查看详细说明](./ning-polish/README.md)

### [ning-write：根据素材撰写新稿](./ning-write/SKILL.md)

希望把笔记、资料或要点整理成中文技术文章、知识分享或系列教程时使用。根据素材、读者和写作目的组织内容，保留事实依据和必要限制。

> 用法提示词示例：用 ning-write 根据这些笔记写一篇面向初学者的技术文章，解释关键概念，保留素材中的限制。

[查看详细说明](./ning-write/README.md)

### [ning-style-write：参考范文写新稿](./ning-style-write/SKILL.md)

希望参考范文的写法撰写新文章时使用。范文提供风格参考，并以新素材为事实和观点依据。

> 用法提示词示例：用 ning-style-write 参考这篇文章的写法，根据我提供的新素材写一篇订阅号文章。

[查看详细说明](./ning-style-write/README.md)

### [ning-skill-review：审查和改进 skill](./ning-skill-review/SKILL.md)

想检查一个 skill 的触发条件、流程、规则、中文表达或执行效果时使用。可以先做快速巡检，也可以要求深查；需要直接修改时，在任务中说明。

> 用法提示词示例：用 ning-skill-review 深查这个 skill，指出具体问题并给出改法。

[查看详细说明](./ning-skill-review/README.md)

### [ning-teach：设计互动课程](./ning-teach/SKILL.md)

想学习新知识或为其他学员制作课程时使用。根据学员基础和学习目标设计课程，结合讲解、练习、思考和实际行动。

> 用法提示词示例：用 ning-teach 帮我设计一门 Agent Skill 入门课程，先了解我的学习目标，再规划大纲。

[查看详细说明](./ning-teach/README.md)

### [ning-thread：分析社区讨论帖](./ning-thread/SKILL.md)

想把社区讨论帖、评论串或论坛话题整体弄清楚时使用：梳理原帖及关联文章、讨论主题、热度、观点交锋和有价值的内容，适合全面理解讨论、调研问题或为写作收集素材。

> 用法提示词示例：用 ning-thread 分析这篇讨论帖，梳理主要观点和争论，我要用它当写作素材。

[查看详细说明](./ning-thread/README.md)

### [ning-comic-cn：英文漫画做成中文标注版](./ning-comic-cn/SKILL.md)

仅手动唤起（`disable-model-invocation: true`）。把英文漫画（CBR/CBZ 原画质）逐页转写翻译，中文直接排进气泡（英文被盖掉，原文另存台词 Markdown），旁白/画面文字加红框小标签，必要时在页面空白处补【背景】/【人物】注释。支持整期汉化、续做某几页、改译或重排；整期做完可打包成成书（压缩包类/EPUB/图片文件夹输入 → CBZ，PDF 输入 → PDF）。

> 用法提示词示例：用 ning-comic-cn 继续做 Secret Wars 000 第 4 页的中文标注，沿用现有配置和样式。

[查看详细说明](./ning-comic-cn/README.md)

简单区分：**润色现有稿件**用 `ning-polish`；**根据素材写新稿**用 `ning-write`；**参考范文、用新素材写稿**用 `ning-style-write`；**检查或改进 skill**用 `ning-skill-review`；**设计互动课程**用 `ning-teach`；**分析讨论帖**用 `ning-thread`；**漫画中文化**用 `ning-comic-cn`；**做 VOX 讲解短视频**用 `ning-vox`。

### [ning-vox：VOX 风格中文讲解短视频](./ning-vox/SKILL.md)

仅手动唤起（`disable-model-invocation: true`）。把一篇文案或素材，和助手一步步做成 60 秒左右的 VOX 风格知识讲解短视频并交付本地 MP4：口播稿（老王式）、配音（豆包语音合成 3.0「渊博小叔 3.0」/ 本人录音 / 无声）、三套画风（VOX 风格、折纸风格、Excalidraw 风格）、分镜、AI 画面、字幕、BGM、合成、封面与发布素材。准备工作（素材、时长画幅、风格、配音账号、环境）开工前一次备好，默认在豆包云端沙箱完成，用户电脑不用装环境。

> 用法提示词示例：用 ning-vox 把这篇文案做成一条 60 秒的 VOX 讲解视频，发视频号，风格你来推荐。



## 在Agent中安装使用（codex为例）

1. 将需要的 skill **整个目录**复制到目标项目的 `.agents/skills/`，或复制到用户级的 `~/.agents/skills/`。
2. 开始新会话，描述你要完成的任务；也可以直接指定 skill 名称。

例如，在目标项目根目录中安装 `ning-polish`。请先确认目标位置没有同名目录，以免覆盖已有文件：

```bash
mkdir -p .agents/skills
cp -R /path/to/ning-skills/ning-polish .agents/skills/
```

把 `/path/to/ning-skills` 换成仓库在自己电脑上的位置；其他 skill 也可按需复制。其他工具的安装目录和发现方式可能不同，请查看对应工具说明。

`ning-polish` 的可选检查脚本需要 Python 3；`ning-skill-review` 的自检脚本需要 Bash 和常见命令行工具；`ning-comic-cn` 需要 Python 3 + Pillow（解 CBR 需 bsdtar，PDF 需 PyMuPDF 或 pdftoppm）；`ning-vox` 需要 Python 3 + Pillow + numpy + ffmpeg + 中文字体（语音合成另需火山引擎豆包语音 API Key，或改用真人录音 / 无声字幕版）。这些检查不能替代人工核对内容。



## 关于skills使用的日志

提供 `references/cases.example.md` 的 skill 包含空白记录模板，可用于在本地记录使用情况并辅助改进。使用时可复制一份在同目录并命名为 `cases.md`；仓库会忽略这些本地记录。



## 致谢与使用条款

`ning-skill-review` 基于 Matt Pocock 的 [writing-for-agents](https://github.com/mattpocock/skills/tree/main/skills/productivity/writing-for-agents) 整理和改写；`ning-teach` 基于其 [teach](https://github.com/mattpocock/skills/blob/main/skills/productivity/teach/SKILL.md) 改写。原项目的 MIT 许可通知分别保存在 [`ning-skill-review/UPSTREAM-LICENSE`](./ning-skill-review/UPSTREAM-LICENSE) 和 [`ning-teach/UPSTREAM-LICENSE`](./ning-teach/UPSTREAM-LICENSE)。本仓库采用 [MIT 许可证](./LICENSE)。
