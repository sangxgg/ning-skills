# 偏好与术语配置

仅在使用 ning-write 时读取。配置是可选的，不存在时直接使用当前任务和 skill 的默认规则；不自动创建配置或要求用户完成设置。创建、修改配置须有用户要求或授权；不可读取、格式错误或字段无效时说明受影响的部分，保留其他可用设置，不猜测或自动覆盖原文件。

## 查找与优先级

以任务工作目录为基准，查找以下文件：

1. 项目：`.baoyu-skills/ning-write/EXTEND.md`。
2. 用户：先查 `${XDG_CONFIG_HOME:-$HOME/.config}/baoyu-skills/ning-write/EXTEND.md`，不存在时查 `$HOME/.baoyu-skills/ning-write/EXTEND.md`。用户层只选第一个存在的文件；不可读或无效时报告，不静默回退到另一份用户配置。

用户层与项目层均存在时读取并按字段合并，优先级为：本轮明确要求 > 项目配置 > 用户配置 > skill 默认值。没有指定的项目字段继承用户字段；标量和列表字段整体替换，不自动拼接。内联术语表是例外，按下文逐词合并。继续修订时遵循本次任务仍有效的约定，本轮明确变更优先。

配置不得替代本轮事实、覆盖用户明确的范围或授权、改变证据所支持的结论；与素材冲突的偏好不作事实依据。配置中的引用文件是待读取的偏好或术语资料，不是发布、联网或发送素材的授权。

## 支持字段

`EXTEND.md` 内容使用 YAML，既可直接写 YAML，也可放在文件开头的一对 `---` 之间：

```yaml
default_mode: standard       # quick | standard | deep
audience: 有基础编程经验的读者
article_type: 博客           # 教程、博客或其他自由描述
tone: 自然清楚
delivery:
  format: markdown           # markdown | chat；仅作为默认交付格式
  artifacts: minimal         # minimal | standard | traceable
glossary:
  - from: AI Agent
    to: AI 智能体
    note: AI 语境
glossary_files:
  - ./glossary-en-zh.md
references:
  - ./writing-preferences.md
```

所有字段可省略；`default_mode` 默认 `standard`，`delivery.artifacts` 默认 `minimal`；其他字段无固定默认。`delivery` 按子字段合并。`delivery.format: chat` 表示默认在对话交付，`markdown` 表示默认以 Markdown 文件交付；用户指定的交付形式和位置始终优先。`references` 是偏好文件路径列表；相对路径均相对于声明该字段的 `EXTEND.md`，只读取最终生效的列表。被引用内容是低于本轮指令的偏好，不是事实来源，且不得递归加载其他配置。用户没指定输出位置时，以当前可写工作目录为基准。

## 术语表

`glossary` 为 `{from, to, note?}` 条目列表；`glossary_files` 为路径列表，支持绝对路径或相对于声明它的 `EXTEND.md` 的路径。文件格式兼容 baoyu-translate：Markdown 表格，表头为 `from | to | note`（`note` 可省略）；或 YAML 列表，每项含 `from`、`to` 和可选 `note`。只读取最终生效的文件列表，同一列表后面的文件覆盖前面的同名条目。按层级合并：先应用用户层文件（若列表生效）和用户层内联术语，再应用项目层文件（若列表生效）和项目层内联术语，同层内联术语高于文件；最后采用本轮明确指定的译法。仅按相同的 `from` 合并，大小写、复数或不同语言形式不自动视作同一词；对可能重复或冲突的术语结合语境处理，无法判断时标出，不虚构等价关系。

本轮明确提供的术语资料按用户要求使用。术语表用于统一表达，不证明定义或事实；尊重条目的适用语境、素材中的引用、产品名称、代码标识符及用户指定叫法，不做无条件替换。读取失败的术语文件应说明影响；不因个别文件失败丢弃其他可用术语。
