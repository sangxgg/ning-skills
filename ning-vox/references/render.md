# 画面制作与合成

整片只需要一种合成工具：`scripts/build_video.py`。它读 `03-画面/timeline.json`，把镜头（图片或视频片段）、字幕条、章节标、画面文字牌和音轨合成 MP4（H.264 + AAC）。

## 1. 两条路线

| | 路线 A：AI 无字底图 + 程序动效（默认） | 路线 B：AI 分镜图 + 图生视频 |
|---|---|---|
| 做什么 | 每镜 1 张无字底图；程序做缓推/平移/微动，字幕与标签程序画 | 每镜 1 张图 → 图生视频出 6–8 秒 clip |
| 工具 | `image_gen` / `image_edit` + `build_video.py` | 同上 + `video_generation` + `build_video.py` |
| 成本 | 最低、最可控、可反复重渲 | 每镜要生成视频，贵、慢，可能穿帮 |
| 适合 | 01 VOX 风格、03 Excalidraw 风格、04 贴纸科普风、02 折纸风格（滑入/翻开等可用首尾帧或直接 A） | 02 折纸风格（纸片运动、翻页、拉出）；01 VOX 风格要「标签拍上/圈线画出」可用首尾帧 |
| 混用 | 可以：需要真运动的镜用 `clip`，其余用 `image` | |

**先选路线再生成图**：走 B 的镜头，底图要按图生视频的要求出（构图稳定、无待新增元素）。

**原图与参考（两条路线都先做）**：
- 原文里跟内容相关的截图 / 示意图 / 图表 / 照片，直接当对应镜头的**主元素**：原图裁到关键区域贴上，或 `image_edit` 参考原图转成目标风格（保留布局、文字位置、图标）；不要自己画示意图（见 `styles.md`「画面素材」）。
- 真实产品界面、真实人物，原文没图就 `image_search` / `general_search` 找真实截图或本人照片，存 `03-画面/参考/` 再 `image_edit` 参考转绘；来源记 `03-画面/参考图来源.md`，每镜提示词记 `03-画面/生图提示词.md`。

## 2. 路线 A：定妆图 → 每镜无字底图

1. **定妆图**（1 张，确认点 ④）：用 `image_gen` 按 `styles.md` 对应风格的风格块生成，锁定配色/材质/光照/主角；存 `03-画面/定妆图.png`。走 B 时它也是每镜的参考图（`image_edit` 或参考图生成）。
2. **先做前 1–2 镜 → 试片**（确认点 ④，见 SKILL 第 5 步）：只出前 1–2 镜的无字底图（有原文截图的镜，直接按上面「原图与参考」贴原图或原图转绘），渲染带字幕和旁白的试片（十来秒，时长 T = 最后一镜的 end）；逐步确认时等用户认可风格、节奏、字幕观感（确认点 ④），一次授权时试片发出即继续；之后批量出其余镜头（确认点 ⑤）。
3. **每镜底图**（确认点 ⑤）：按风格块 + 分镜的画面主体与关系生成；每镜 2–3 张候选，选最干净的一张；定稿存 `03-画面/镜01.png`（16:9 用 1920×1080，9:16 用 1080×1920；生成出来比例不对就让工具裁切或重出）。
4. **底图留白**：
   - 底部 12–15% 留给字幕条，不要放关键主体；
   - 左上角 5–15% 留给章节标；
   - 画面里**不要任何文字、字母、年份、数字**（中文标签用 `labels` 后加，数字进字幕）。
5. 写 `timeline.json`（见 §4），每镜用 `image` + `motion`：

| motion | 效果 | 适合 |
|---|---|---|
| `zoom_in`（默认） | 从 1.0 缓推到 1+zoom | 大多数镜头 |
| `zoom_out` | 从 1+zoom 缓拉到 1.0 | 揭晓全貌、收尾 |
| `pan_lr` / `pan_rl` | 保持放大，从左到右 / 从右到左平移 | 横向展开的拼贴、时间线 |
| `zoom_in_pan` | 缓推 + 轻微横移 | 有纵深感的画面 |
| `static` | 不动 | 需要静止看的图表 |

`zoom` 默认 0.06（6%），折纸/Excalidraw 可 0.04–0.06；VOX 风格 0.06–0.08。运动按镜时长线性铺满，不需要手工配关键帧。

## 3. 路线 B：图生视频

1. 先做 1 镜试穿帮（放在确认点 ④ 的试片里，不单独等一轮）：`video_generation` 用首帧 = 定妆图/首镜图，时长 6–8 秒，提示词用 `styles.md` 的「图生视频模板 + 该镜 ACTION」。
2. 检查穿帮：纸片融化/变形/新增物体/文字乱码 → 缩小动作重出；通过再批量生成其余镜头。
3. clip 存 `03-画面/镜头01.mp4`（建议 1080p、30fps；比目标镜长短一点没关系，`build_video.py` 会循环补足，多出来的会截断）。
4. `timeline.json` 里该镜写 `"clip": "镜头01.mp4"`，`start`/`end` 是它在**成片时间轴**上的起止：从 0 起首尾相接，切点取段落边界（上一段旁白的 `end`），不要照抄段落 `start`（见下面「两套时间」）。

## 4. timeline.json 规范

放在 `03-画面/timeline.json`；所有路径相对该文件所在目录（也可写绝对路径）。

```json
{
  "size": [1920, 1080],
  "fps": 30,
  "style": "vox",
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
     "color": "#c63426", "bg": "paper", "angle": -4, "enter": "slap", "jitter": 1.5}
  ],
  "sfx": [
    {"t": 1.0, "kind": "paper_slap"}, {"t": 3.2, "kind": "tick", "gain_db": -3}, {"t": 5.0, "kind": "rip"}
  ]
}
```

| 字段 | 说明 |
|---|---|
| `size` / `fps` | 画幅：[1920,1080] 或 [1080,1920]；fps 默认 30。命令行 `--size` 可覆盖（草稿用 960x540 更快） |
| `style` | `vox`（VOX 风格）/ `origami`（折纸风格）/ `excalidraw`（Excalidraw 风格）/ `sticker`（贴纸科普风）/ `plain`：决定字幕条与章节标样式（见 §6；`sticker` 用深色圆角字幕条 + 白字，强调色橙 `#ff5a36`，章节标「编号 · 关键词」）。旧写法 `collage` / `paper` / `swiss` 自动映射成 `vox` / `origami` / `excalidraw` |
| `highlight_color` | 可选，覆盖强调色（默认按 style） |
| `step_fps` | 可选，默认 0（连续）。设成 `12`：镜头运动按 12fps 步进、放在 30fps 时间线上——VOX 风格的手作顿挫感；只影响静帧镜头的推拉，不影响字幕/标签 |
| `shots[]` | `start`/`end` 秒（成片时间轴）；`image` 或 `clip` 二选一；图片带 `motion`/`zoom`。镜头从 0 起首尾相接盖满全片 |
| `subtitles[]` | `start`/`end`/`text`（可含 `\n`）/`highlight`（要高亮的词数组）。有旁白时可不写、传 `--manifest` 自动生成；**路径 C（无声）必须写在这里** |
| `chips[]` | 左上角章节标：`num`（可空，跟旁白「第一…第七」走）+ `label`（2–6 字关键词）+ 起止 |
| `labels[]` | 画面文字牌：`text`、`x`/`y`（0–1，中心点）、`size`（1080p 基准像素，默认 56）、`color`、`bg`（`paper` 撕纸 / `box` 深色块 / `marker` 荧光笔色带（默认 Vox 黄 `#ffe066`，可用 `marker_color` 换色，如朱红 `#c63426`）/ `none` 描边字）、`highlight`、起止、`angle`（旋转角度，度；正数 = 逆时针 / 左低右高，负数 = 顺时针 / 左高右低；默认 0。**底图纸面是斜的就填成跟纸面平行**，同一张纸上的标签用同一个 `angle`）。**VOX 可选**：`enter: "slap"` 拍上入场（1.06→0.97→1.01→1.0，12fps 步进，比默认上浮更像手贴）；`jitter: 1.5` 种子手摆微抖（±px，6fps，逐帧确定） |
| `sfx[]` | 画面音效 cue（VOX 可选）：`t` 秒、`kind`（`paper_slap` 纸拍 / `tick` 滴答 / `whoosh` 滑动 / `rip` 撕纸 / `stamp` 盖章 / `pop`）、`gain_db`；跟画面共用同一张时间表，由 `mix_bgm.py --sfx-from 03-画面/timeline.json` 确定性合成混入 |

**两套时间别混用**（`build_video.py` 校验按这个口径，混了会直接报错）：

| | 字幕 / 旁白时间 | 镜头时间（shots） |
|---|---|---|
| 来源 | `manifest.json` 每段的 `start`/`end`（带片头 0.20s 留白、段间 0.28/0.55s 停顿）；路径 C 按 5.0 字/秒写的 `subtitles` | 从 0 开始连续铺满的成片时间轴 |
| 首镜 | 第一段常从 0.20 起 | 必须从 **0** 起 |
| 相邻 | 段与段之间有 0.28 / 0.55s 空隙 | 上一镜 `end` = 下一镜 `start`，不留空、不重叠 |
| 末镜 | 末段 `end` 常比 `--total` 早 0.2–1s | 延伸到成片结束（末段 `end` 或 `--total`） |
| 用途 | `subtitles`、`chips` 里的 `start`/`end` | 分镜表「起止」、`shots` 的 `start`/`end` |

切点仍按旁白段落边界挑（一镜 6–8 秒，不在句子中间切）：一镜结束处的切点 = 那一镜最后一段旁白的 `end`。例：段 01 为 0.20–3.20、段 02 为 3.48–6.10、末段到 58.9，`--total 60` → 镜 1 `0–3.20`、镜 2 `3.20–6.10`、…末镜 `…–60.0`。

**写 timeline 的顺序**：先按上面规则填 shots（0 起、首尾相接、盖到成片结束）→ 再把 `manifest.json` 段落起止抄进 subtitles（路径 C 自己写 subtitles）→ 按分镜加 chips / labels → 跑 `--preview-at` 看几帧 → 调坐标/字号。

## 5. build_video.py 用法与校验

```bash
# 整片（有旁白，旁白已混 BGM；没有 BGM 就传 旁白定稿.wav）
python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json \
  --audio 02-旁白/带BGM.wav --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt

# 试片：timeline-trial.json 只放前 1–2 镜；T = 最后一镜的 end（两镜各 6 秒就是 12，8.5+8.5 就是 17）；必须显式 --total $T
T=17   # 照实填，别照抄 15（写大了会报「--total 超过镜头结尾」）
python3 scripts/build_video.py --timeline 03-画面/timeline-trial.json --manifest 02-旁白/manifest.json \
  --audio 02-旁白/旁白定稿.wav --total $T --out 05-成片/试片-${T}s.mp4
# 竖屏试片草稿：--size 540x960（保持 9:16）；横屏草稿 960x540；不加就用 timeline 的 size
python3 scripts/build_video.py --timeline 03-画面/timeline-trial.json --manifest 02-旁白/manifest.json \
  --audio 02-旁白/旁白定稿.wav --total $T --size 540x960 --out 05-成片/试片-${T}s.mp4

# 路径 C 的试片（无旁白、不加 BGM）：字幕写在 timeline-trial.json 里，不传 --audio、不传 --manifest
python3 scripts/build_video.py --timeline 03-画面/timeline-trial.json \
  --total $T --out 05-成片/试片-${T}s.mp4

# 路径 C（无声字幕版）：没有 manifest，字幕必须直接写进 timeline 的 subtitles；显式 --total
python3 scripts/build_video.py --timeline 03-画面/timeline.json --audio 04-配乐/bgm.m4a \
  --total 60 --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt
python3 scripts/build_video.py --timeline 03-画面/timeline.json --total 60 \
  --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt            # 纯无声：不传 --audio，成片无音轨

# 只出几帧静帧自查（不编码，秒出）
python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json \
  --preview-at 1.0,7.5,13.0 --preview-dir 03-画面/预览

# 竖屏整片
python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json \
  --audio 02-旁白/带BGM.wav --size 1080x1920 --out 05-成片/成片.mp4
```

常用参数：`--total`（强制总时长，见下）、`--crf`（默认 18）、`--preset`（默认 medium）、`--no-subtitles` / `--no-chips`、`--font` + `--font-index`（指定中文字体）、`--ffmpeg`。

**音效 cue（VOX 可选）**：把 `sfx` 写进 `timeline.json` 后，混 BGM 时多带一个参数就能混进去（确定性合成，同参数同结果）：
```bash
python3 scripts/mix_bgm.py 02-旁白/旁白定稿.wav 04-配乐/bgm.m4a 02-旁白/带BGM.wav --sfx-from 03-画面/timeline.json
```
`kind`：`paper_slap`（纸拍，标签拍上时）/ `tick`（滴答）/ `whoosh`（滑动）/ `rip`（撕纸）/ `stamp`（盖章）/ `pop`；`gain_db` 默认 0，负值更轻。**音效宁少勿多**：一镜最多 1–2 个，只在关键 hit 上（拍上、撕开、翻页、结论出现），不要每个元素入场都配。

**先校验再渲染**：不合格直接报错退出（退出码 1），不会静默出坏片。

| 校验 | 触发条件 | 怎么办 |
|---|---|---|
| 字幕来源 | timeline 没 `subtitles` 也没 `--manifest` | 有旁白加 `--manifest`；路径 C 把字幕写进 timeline；真不要字幕加 `--no-subtitles` |
| manifest | 传了 `--manifest` 但文件不存在 | 路径 C 没有 manifest，改把字幕写进 timeline |
| 镜头 | `shots` 为空；首镜不在 0；相邻镜空隙或重叠 > 0.05s；图片/clip 文件不存在 | 修 timeline，让 shots 从 0 起首尾相接、文件存在 |
| 图片/clip 坏文件 | 图片打不开/损坏；clip 解码失败（会指出镜号和 ffmpeg 报错） | 重新导出或换掉该镜文件，不会补黑帧凑合出片 |
| 字幕超长 | 字幕晚于成片结束（只提示，不报错） | 画面只显示到成片结尾；导出的 SRT 会按成片时长裁切（超出的条丢弃、跨尾的截断） |
| 音轨 | `--audio` 文件不存在或读不出时长 | 检查路径与文件 |
| 总时长 | `--total` 超过镜头结尾；或音轨比总时长短（片尾会静音）；音轨比成片长会截断并提示 | 补镜头 / 改 `--total` / 换音轨 |

时长取法：传 `--total` 就按它；不传时取 **min(音轨时长, 镜头结尾)**；没有音轨取镜头结尾（不会自动加尾巴）。所以试片（镜头只到 T、音轨 60s）不传 `--total` 也只出 T，但规范写法仍要显式传 `--total $T`（T = 最后一镜的 end，不是写死的 15）；路径 C 一律显式 `--total`。`--total` 超过镜头结尾会报错（镜头没盖满），不自动补齐。

输出：H.264（yuv420p）+ AAC 192k 48kHz（无音轨时只有视频流）、`+faststart`、30fps；日志会打印帧进度、实际总时长与音轨情况。`--srt` 导出的字幕按成片时长裁切：`start` 不早于成片结尾的条丢弃，`end` 超过成片结尾的截断到成片结尾。ffmpeg 查找顺序：`--ffmpeg` → `NING_VOX_FFMPEG` / `FFMPEG` → PATH → 常见路径（含 macOS bilibili 自带）。

## 6. 字幕条、章节标与文字牌的样式

| style | 字幕条 | 强调色 | 章节标 |
|---|---|---|---|
| `vox` / `origami` | 米白撕纸 + 墨色字，底部居中 | 朱红 `#c63426`（`origami` 用暖橙 `#d98a2b`） | 朱红方块白字编号 + 米白撕纸条关键词 |
| `excalidraw` / `plain` | 深灰半透明圆角条 + 白字 | 橙 `#e07a1f`（`plain` 用 `#ffd166`） | 深色圆角条「编号 · 关键词」 |

- 字幕自动换行（中文按字、英文按词），单行最长约画面宽 74–82%；关键词用 `highlight` 上色。
- 字幕底边距：横屏 5.5%、竖屏 8.5%；章节标在左上（约 3.4% / 5.6% 处），右上角永远留空。
- 字幕条与章节标出现时有 0.15–0.22 秒的小入场（上浮/拍入），不用手工做。
- 字幕时间：优先按 `manifest.json` 每段 start/end；长段用 `--manifest` 自动按句号/问号/叹号拆，逗号只拆超过 26 字的段。手工写 `subtitles` 时，一条 ≤ 20 字最舒服。

## 7. 封面（发布用）

发布素材要求与 `发布文案.md` 见 [`publish.md`](publish.md)；这里只说封面怎么出。两张，二选一（推荐第一种）：

1. `image_gen` 生成：按成片风格写 **竖版 3:4** 和 **横版 4:3** 各一张：主字 2–8 字（如「榨出 AI 智能体 更多价值」），副标一句（如「标准答案 · 7 个习惯」）；出字乱码就重出或改用方案 2。存 `05-成片/封面-竖3x4.png`、`05-成片/封面-横4x3.png`（目标尺寸 **1200×1600** 与 **1600×1200**；出图尺寸不精确没关系，第 7 步 `publish_pack.py` 会中心裁切规整）。封面里有作者/人物形象时，用用户给的参考图原像素拼版，生图模型不重画人脸。
2. 截帧兜底（没有生图能力时）：`build_video.py --preview-at 0.8 --preview-dir 05-成片` 出 `预览-0.8s.jpg`，第 7 步跑 `publish_pack.py 05-成片 --from-frame 05-成片/预览-0.8s.jpg` 从这一帧裁出两张（验收里写明是截帧兜底）。

## 8. 帧检查与试片

- 每次改完 timeline，先 `--preview-at` 抽查首镜、中段、末镜各 1 帧：字幕有没有压主体、有没有出框、文字牌坐标对不对、章节标编号对不对。
- 试片用前 1–2 镜（十来秒）：`timeline-trial.json` 的 shots 从 0 连续排到最后一镜，**T = 最后一镜的 `end`**（如两镜 0–8.5、8.5–17 则 T=17），命令**显式带 `--total $T`**，文件名和给用户的秒数也用同一个 T；照抄 15 而镜头只到 12 会被校验拒绝。竖屏试片草稿用 `--size 540x960`（保持 9:16；或直接用 timeline 的 1080×1920），不要用横屏尺寸预览竖屏。**试片一律不加 BGM**（配乐到第 6 步合成正式片时才生成并加入）：路径 A/B 传 `--audio 02-旁白/旁白定稿.wav`；路径 C 把字幕写进 `timeline-trial.json`，不传 `--audio`、不传 `--manifest`，出的是纯无声试片。
- 定妆图和试片放同一条消息发给用户（确认点 ④；一次授权照常发、不等）；逐步确认时通过后再批量出其余镜头（确认点 ⑤，一次授权同样不等），再渲染整片。整片渲染 60 秒 1080p 约 15–40 秒（视机器）。