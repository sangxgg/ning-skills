# Ning Skills

三个面向中文写作和 skill 维护的工具：

- **ning-polish**：润色中文文章和课程稿，默认保留原意、作者语气和专业准确性；也可按要求审校。
- **ning-style-write**：参考范文的写法，依据新素材撰写文章或系列教程。
- **ning-skill-review**：检查现有 skill 的触发、结构、中文表达及执行效果，并按要求提出建议或修改。

## 在 Codex 中使用

将需要的 skill **整个目录**复制到目标项目的 `.agents/skills/`，或复制到用户级的 `~/.agents/skills/`。例如在项目根目录：

```bash
mkdir -p .agents/skills
cp -R /path/to/ning-skills/ning-polish .agents/skills/
```

把 `/path/to/ning-skills` 换成仓库在自己电脑上的位置；另外两个 skill 也按需复制。开始新会话后，可以直接说出任务或指定 skill 名称。其他工具的安装目录和发现方式可能不同，请查看对应工具说明。

`ning-polish` 的可选检查脚本需要 Python 3；`ning-skill-review` 的自检脚本需要 Bash 和常见命令行工具。这些检查不能替代人工核对内容。

## 本地日志

每个 skill 的 `references/cases.example.md` 是空白记录模板。需要记录时，可复制为同目录的 `cases.md`。仓库忽略各 skill 的 `cases.md`，以免默认分享个人历史；复制 skill 到别处或使用其他分享方式时，也应检查是否带上本地日志及其他不想分享的文件。日志不是执行 skill 的前提。

## 致谢与使用条款

`ning-skill-review` 基于 Matt Pocock 的 [writing-for-agents](https://github.com/mattpocock/skills/tree/main/skills/productivity/writing-for-agents) 整理和改写，原项目的 MIT 许可通知保存在 `ning-skill-review/UPSTREAM-LICENSE`。本仓库新增内容的许可尚未指定；如需对外发布和明确他人的使用权限，应先由维护者确定适用许可。
