# 画面制作与合成

整片只需要一种合成工具：`scripts/build_video.py`。它读 `03-画面/timeline.json`，把镜头（图片或视频片段）、字幕条、章节标、画面文字牌和音轨合成 MP4（H.264 + AAC）。

## 1. 两条路线

| | 路线 A：AI 无字底图 + 程序动效（默认） | 路线 B：AI 分镜图 + 图生视频 |
|---|---|---|
| 做什么 | 每镜 1 张无字底图；程序做缓推/平移/微动，字幕与标签程序画 | 每镜 1 张图 → 图生视频出 6–8 秒 clip |
| 工具 | `image_gen` / `image_edit` + `build_video.py` | 同上 + `video_generation` + `build_video.py` |
| 成本 | 最低、最可控、可反复重渲 | 每镜要生成视频，贵、慢，可能穿帮 |
| 适合 | 01 编辑拼贴、04 手绘、02 漫画（简单动作）、03 纸艺（滑入/翻开等可用首尾帧或直接 A） | 03 纸艺（纸片运动、翻页、拉出）、02 漫画（角色动作） |
| 混用 | 可以：需要真运动的镜用 `clip`，其余用 `image` | |

**先选路线再生成图**：走 B 的镜头，底图要按图生视频的要求出（构图稳定、无待新增元素）。

## 2. 路线 A：定妆图 → 每镜无字底图

1. **定妆图**（1 张，用户确认点 ④）：用 `image_gen` 按 `styles.md` 对应风格的风格块生成，锁定配色/材质/光照/主角；存 `03-画面/定妆图.png`。走 B 时它也是每镜的参考图（`image_edit` 或参考图生成）。
2. **每镜底图**（确认点 ⑤）：按风格块 + 分镜的画面主体与关系生成；每镜 2–3 张候选，选最干净的一张；定稿存 `03-画面/镜01.png`（16:9 用 1920×1080，9:16 用 1080×1920；生成出来比例不对就让工具裁切或重出）。
3. **底图留白**：
   - 底部 12–15% 留给字幕条，不要放关键主体；
   - 左上角 5–15% 留给章节标；
   - 画面里**不要任何文字、字母、年份、数字**（中文标签用 `labels` 后加，数字进字幕）。
4. 写 `timeline.json`（见 §4），每镜用 `image` + `motion`：

| motion | 效果 | 适合 |
|---|---|---|
| `zoom_in`（默认） | 从 1.0 缓推到 1+zoom | 大多数镜头 |
| `zoom_out` | 从 1+zoom 缓拉到 1.0 | 揭晓全貌、收尾 |
| `pan_lr` / `pan_rl` | 保持放大，从左到右 / 从右到左平移 | 横向展开的拼贴、时间线 |
| `zoom_in_pan` | 缓推 + 轻微横移 | 有纵深感的画面 |
| `static` | 不动 | 需要静止看的图表 |

`zoom` 默认 0.06（6%），纸艺/手绘可 0.04–0.06；编辑拼贴 0.06–0.08。运动按镜时长线性铺满，不需要手工配关键帧。

## 3. 路线 B：图生视频

1. 先生成 1 镜试片（确认点 ⑤ 前的小闸门）：`video_generation` 用首帧 = 定稿图，时长 6–8 秒，提示词用 `styles.md` 的「图生视频模板 + 该镜 ACTION」。
2. 检查穿帮：纸片融化/变形/新增物体/文字乱码 → 缩小动作重出；通过再批量生成其余镜头。
3. clip 存 `03-画面/镜头01.mp4`（建议 1080p、30fps；比目标镜长短一点没关系，`build_video.py` 会循环补足，多出来的会截断）。
4. `timeline.json` 里该镜写 `"clip": "镜头01.mp4"`，`start`/`end` 是它在整片里的起止（一般取旁白该段的 start/end）。

## 4. timeline.json 规范

放在 `03-画面/timeline.json`；所有路径相对该文件所在目录（也可写绝对路径）。

```json
{
  "size": [1920, 1080],
  "fps": 30,
  "style": "collage",
  "shots": [
    {"start": 0.0, "end": 7.5, "image": "镜01.png", "motion": "zoom_in_pan", "zoom": 0.07},
    {"start": 7.5, "end": 14.2, "clip": "镜头02.mp4"}
  ],
  "subtitles": [
    {"start": 0.2, "end": 3.0, "text": "我们大多数人怎么用 AI？", "highlight": ["AI"]}
  ],
  "chips": [
    {"start": 7.5, "end": 14.2, "num": "1", "label": "交代任务"}
  ],
  "labels": [
    {"start": 1.0, "end": 6.5, "text": "只问一句", "x": 0.38, "y": 0.26, "size": 64,
     "color": "#c63426", "bg": "paper"}
  ]
}
```

| 字段 | 说明 |
|---|---|
| `size` / `fps` | 画幅：[1920,1080] 或 [1080,1920]；fps 默认 30。命令行 `--size` 可覆盖（草稿用 960x540 更快） |
| `style` | `collage` / `paper` / `comic` / `swiss` / `plain`：决定字幕条与章节标样式（见 §6） |
| `highlight_color` | 可选，覆盖强调色（默认按 style） |
| `shots[]` | `start`/`end` 秒；`image` 或 `clip` 二选一；图片带 `motion`/`zoom`。镜头要首尾相接盖满全片 |
| `subtitles[]` | `start`/`end`/`text`（可含 `\n`）/`highlight`（要高亮的词数组）。不写就传 `--manifest` 自动生成 |
| `chips[]` | 左上角章节标：`num`（可空，跟旁白「第一…第七」走）+ `label`（2–6 字关键词）+ 起止 |
| `labels[]` | 画面文字牌：`text`、`x`/`y`（0–1，中心点）、`size`（1080p 基准像素，默认 56）、`color`、`bg`（`paper` 撕纸 / `box` 深色块 / `none` 描边字）、`highlight`、起止 |

**写 timeline 的顺序**：先照 `manifest.json` 填 shots 的起止与 subtitles 的起止 → 再按分镜加 chips / labels → 跑 `--preview-at` 看几帧 → 调坐标/字号。

## 5. build_video.py 用法

```bash
# 整片（旁白已混 BGM）
python3 scripts/build_video.py --timeline 03-画面/timeline.json --audio 02-旁白/带BGM.wav \
  --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt

# timeline 没写 subtitles：用 manifest 自动按语气段拆句、按字数分配时间
python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json \
  --audio 02-旁白/带BGM.wav --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt

# 只出几帧静帧自查（不编码，秒出）
python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json \
  --preview-at 1.0,7.5,13.0 --preview-dir 03-画面/预览

# 15 秒试片 / 草稿
python3 scripts/build_video.py --timeline 03-画面/timeline-trial.json --audio 02-旁白/带BGM.wav \
  --out 05-成片/试片-15s.mp4 --size 960x540

# 竖屏
python3 scripts/build_video.py --timeline 03-画面/timeline.json --audio ... --out ... --size 1080x1920
```

常用参数：`--total`（强制总时长；默认取音轨时长，没音轨取镜头结尾 + 0.8s）、`--crf`（默认 18）、`--preset`（默认 medium）、`--no-subtitles` / `--no-chips`、`--font` + `--font-index`（指定中文字体）、`--ffmpeg`。

输出：H.264（yuv420p）+ AAC 192k 48kHz、`+faststart`、30fps；日志会打印帧进度与最终路径。ffmpeg 查找顺序：`--ffmpeg` → `NING_VOX_FFMPEG` / `FFMPEG` → PATH → 常见路径（含 macOS bilibili 自带）。

## 6. 字幕条、章节标与文字牌的样式

| style | 字幕条 | 强调色 | 章节标 |
|---|---|---|---|
| `collage` / `paper` | 米白撕纸 + 墨色字，底部居中 | 朱红 `#c63426`（paper 用暖橙 `#d98a2b`） | 朱红方块白字编号 + 米白撕纸条关键词 |
| `comic` / `swiss` / `plain` | 深灰半透明圆角条 + 白字 | 橙 `#e07a1f`（plain `#ffd166`） | 深色圆角条「编号 · 关键词」 |

- 字幕自动换行（中文按字、英文按词），单行最长约画面宽 74–82%；关键词用 `highlight` 上色。
- 字幕底边距：横屏 5.5%、竖屏 8.5%；章节标在左上（约 3.4% / 5.6% 处），右上角永远留空。
- 字幕条与章节标出现时有 0.15–0.22 秒的小入场（上浮/拍入），不用手工做。
- 字幕时间：优先按 `manifest.json` 每段 start/end；长段用 `--manifest` 自动按句号/问号/叹号拆，逗号只拆超过 26 字的段。手工写 `subtitles` 时，一条 ≤ 20 字最舒服。

## 7. 封面

二选一（推荐第一种）：

1. `image_gen` 生成：按成片风格写 4:3 和 3:4 两张，主字 2–8 字（如「榨出 AI 智能体 更多价值」），副标一句（如「标准答案 · 7 个习惯」）；出字乱码就重出或改用方案 2。存 `05-成片/封面-横4x3.png`、`05-成片/封面-竖3x4.png`（宽 > 1000px）。
2. 截帧当封面：`build_video.py --preview-at 0.8 --preview-dir 05-成片` 出 `预览-0.8s.jpg`，裁成 4:3 / 3:4。

## 8. 帧检查与试片

- 每次改完 timeline，先 `--preview-at` 抽查首镜、中段、末镜各 1 帧：字幕有没有压主体、有没有出框、文字牌坐标对不对、章节标编号对不对。
- 试片用前 1–2 段（约 15 秒）：`timeline-trial.json` 只放前几镜，音频同一条（`--total` 不用改，`build_video` 会按镜头结尾截断——或直接把 `--total` 设成 15）。
- 试片用户点头后再渲染整片；整片渲染 60 秒 1080p 约 15–40 秒（视机器）。