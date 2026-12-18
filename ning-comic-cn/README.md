# ning-comic-cn

把英文漫画做成中文标注版（开工前先做环境与素材检查、写好处理计划，再按规则逐页处理；整期做完可打包成 CBZ/PDF）：气泡里直接显示中文（英文被盖掉，原文另存台词 Markdown），旁白/画面文字配小标签，必要时在页面空白处补【背景】/【人物】注释。排版自动化，每页人工看页写一份 JSON 定位配置。不绑定任何作品或目录，换一本漫画、换一台电脑、换一个 agent 都能用。

## 适合什么任务

适合给英文原版漫画做整期汉化、续做某几页、改译某页或重排已有标注页。若只要纯文本双语台词（不做图上标注），可直接让助手逐页转写翻译。

## 支持的输入与输出格式

| 原始素材（输入） | 成书输出 | 说明 |
|---|---|---|
| CBR / CBZ | **CBZ** | 首选，原画质、页序稳定 |
| ZIP / RAR / 7z / CB7 | **CBZ** | 压缩包类统一输出 CBZ |
| EPUB（应急） | **CBZ** | 图片常为低清，会先提醒你 |
| 图片文件夹（jpg/png 按页序） | **CBZ** | 按文件名顺序排页 |
| PDF | **PDF** | 与输入保持一致，不重压图片 |

- 输出都是通用阅读器格式，**YACReader** 等 App 可直接打开 CBZ / PDF；整本统一命名为 `<期号名> - 中文标注版.cbz`（或 `.pdf`）。
- 不支持：截图/屏拍图、纯文本稿（没有页面图片无法定位气泡）。
- 缺解包/PDF 工具时会先告诉你，征得同意才装；不想装就换 CBZ/图片文件夹或只出台词文本。

对话提问与确认优先调用运行时自带的用户输入/选择工具（如豆包的 `interaction_ask`、Claude Code 的 `AskUserQuestion`），没有则降级为编号纯文本问答，并尽量把多个待确认项合并成一次提问。

开工前会先做环境与素材检查，然后把「处理计划」摘要（素材、范围、输出格式、目录、环境、批次、风险）发给你，**等你确认后才开始动手**。

调用方式：**仅手动唤起**（SKILL.md frontmatter 里设了 `disable-model-invocation: true`，并配了 `argument-hint`），agent 不会自行触发，需要在提示词里写出技能名或明确指定使用本 skill。

用法提示词示例：

> 用 ning-comic-cn 把 《XXX》第 1 期做成中文标注版。原文件在 `/Users/me/Downloads/xxx.cbr`，成品放桌面。
> 用 ning-comic-cn 继续做 Secret Wars 000 第 4 页的中文标注，沿用现有配置和样式。
> 用 ning-comic-cn 翻译这本漫画的台词，先只出中英对照文本，不做图上标注。

## 使用前准备

- 原始漫画文件（CBR/CBZ 最优）或下载链接；告诉助手放在哪个目录，或直接传附件。没说放哪时助手会问，并默认在桌面 `漫画/` 下按书建文件夹。
- 有 Python 3 环境的 agent 即可（豆包工作自带沙箱 Python + Pillow，直接可用）。其它 agent 若系统 Python 缺 Pillow，助手会先说明再提议在作品目录建独立 `.venv`（需你同意）；解 CBR 需要 `bsdtar`（macOS/Win10+ 自带），PDF 需要 PyMuPDF 或 pdftoppm。
- 中文字体：自动找冬青黑体/苹方/微软雅黑/Noto CJK；Linux 没有中文字体时可指定字体路径或安装字体包（助手会先询问）。

## 目录规程（一书一文件夹）

用户指定的存放目录是 `<总目录>`；**每本书（每期/每册）在 `<总目录>` 下单独一个文件夹** `<期号名> - 中文标注版/`，两本书永不混：

```
<总目录>/                         例：~/Desktop/漫画/ 或 …/秘密战争2015/秘密战争2025CN/
└─ <期号名> - 中文标注版/        例：Secret Wars 000 - 中文标注版/
    ├─ <期号名> - 中文对照台词.md
    ├─ 标注页/<期号名> - 第NN页 - 中文标注.jpg
    ├─ 成书/<期号名> - 中文标注版.cbz（或 .pdf）
    ├─ 输入物/                   原始素材（只读）
    └─ 中间产物/
        ├─ 页面/<期号>/          p001.jpg…（编号=页序）
        ├─ configs/              p<期号>_p<页号>.json
        ├─ 参考/                 缩图、网格裁图
        ├─ 处理计划.md
        └─ .venv/                （按需）
```

书名相同/相近的书，用年份、卷号、期号或副标题区分文件夹名（如 `Secret Wars 2015 001 - 中文标注版/` 与 `Secret Wars 1984 001 - 中文标注版/`）。已有旧项目目录（如 `汉化工具/` + `台词翻译/`）不搬迁；成品仍输出到对应的书文件夹里。

## 如何交付

单页样张用图片卡片发图；逐页成品存 `<作品目录>/标注页/`；整本用 `scripts/pack_book.py` 打包成 `<作品目录>/成书/<期号名> - 中文标注版.cbz` 或 `.pdf`。输出格式跟输入对应：CBZ/CBR/ZIP/RAR/7z/CB7/EPUB/图片文件夹 → **CBZ**，PDF → **PDF**。可指定：哪些期哪些页、是否加【背景】/【人物】注释、只打已标注页还是用原页补齐整期。收尾会说明用了哪套 Python、装了什么。

## 目录

- `SKILL.md`：准备阶段（Gate：扫描盘点 → 确认范围 → 建目录 → 环境准备 → 解页 → 素材准入检查 → 处理计划）→ 正式处理（转写翻译 → 写配置 → 出图 → 质检 → 交付）。
- `scripts/make_page.py`：读 JSON 配置，一页图 → 涂白气泡、按轮廓排中文、画标签与注释，存 JPEG。
- `scripts/scan_inputs.py`：只读扫描目录，盘点素材（格式/页数/疑似期号）、已有进度和建议。
- `scripts/check_env.py`：环境自检（Python/Pillow/中文字体/解包工具/PDF 渲染）。
- `scripts/extract_pages.py`：把 CBR/CBZ/ZIP/RAR/7z/PDF/EPUB/图片文件夹解成 `p001.jpg…`。
- `scripts/inspect_material.py`：素材准入检查（低清页/跨页/空白页/尺寸异常，可生成联系表供目检）。
- `scripts/shrink.py`：缩图到适合读图的尺寸（跨平台）。
- `scripts/pack_book.py`：整本打包成 CBZ（含 ComicInfo.xml）或 PDF（JPG 无损嵌图）。
- `scripts/grid_crop.py`：裁区域叠 50px 网格，量坐标。
- `scripts/find_blank.py`：找纯白空白带（注释/标签落点）。
- `references/workspace-and-inputs.md`：素材格式、目录规程、附件/链接落地、页序。
- `references/environment.md`：依赖清单、沙箱优先、各系统安装命令、降级方案。
- `references/page-layout.md`：配置字段、坐标量法、排字机制、排查表。
- `references/translation-and-notes.md`：转写、翻译、注释规则与示例。
- `references/example-p000_03.json`：一页完整配置样例。
- `references/cases.example.md`：使用记录空白模板。

安装方法见[仓库首页](../README.md)。