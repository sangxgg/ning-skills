# 环境与配音准备

两条线都要在开局（Gate 0.2 / 0.3）一次备好，制作中途不回头找用户要账号或装软件。

## 1. 运行环境怎么选

| | 豆包云端沙箱（云主机，默认） | 用户本机（macOS / Windows / Linux） |
|---|---|---|
| 适合 | 豆包工作等有云沙箱的 agent：所有命令、TTS、渲染都在云上跑 | 没有云沙箱，或用户明确要求在本机跑 |
| Python | 3.12（`python3`） | 系统 python3（≥ 3.9） |
| 依赖 | 通常自带 Pillow 10.4、numpy 1.26、ffmpeg 4.4（含 libx264/aac）、Noto CJK 字体 | 可能要装 Pillow / numpy / ffmpeg / 中文字体 |
| 用户要装的 | 不用装任何东西 | 缺什么装什么，先说明再装 |
| 成片交付 | 云端文件独立：成片用 `present_files` 交付给用户下载 | 文件就在用户电脑上 |

规则：

- **默认选云端沙箱**；用户没特别要求，不在用户电脑上装环境。
- 云端和本机是两台电脑：云端有的文件本机看不到，别对用户说「已经保存到你的电脑」；反过来也一样。
- 只能在本机跑时：先 `python3 scripts/check_env.py`；缺依赖先说清「缺什么、装到哪、大概多大」，用户同意再装。不 `pip install --user`、不 `sudo pip`、不动系统 Python；长期用可以在项目里建 `.venv`。

## 2. 环境自检

```bash
python3 scripts/check_env.py            # 只检查，不发请求
python3 scripts/check_env.py --tts-test # 额外真合成一句，验证 Key / 开通 / 音色授权
```

检查项：OS 与 Python；Pillow；numpy；ffmpeg（含 libx264 与 aac 编码器）；ffprobe；中文字体；TTS Key 是否就位（不打印 Key 内容）。

退出码 0 = 画面合成与音频处理能力就绪；TTS Key 缺失只报警告（可走真人录音或无声版）。

缺依赖时：（Linux 沙箱 / 本机 / macOS）

```bash
# Python 库（Pillow + numpy，仅这两个）
pip install pillow numpy          # 或 pip install --upgrade pillow

# ffmpeg（Linux Ubuntu 沙箱）
sudo apt-get update && sudo apt-get install -y ffmpeg fonts-noto-cjk

# ffmpeg（macOS 有 brew）
brew install ffmpeg

# ffmpeg（Windows）
winget install ffmpeg             # 或 choco install ffmpeg
```

- 装之前先告诉用户要装什么、为什么；装完重跑 `check_env.py`。
- 找不到 `apt` 或没权限：下载静态 ffmpeg（johnvansickle 构建），解压后在命令前加 `FFMPEG=/路径/ffmpeg` 或把可执行文件放 `~/.config/ning-vox/ffmpeg`。
- 字体：Linux 用 `fonts-noto-cjk`；macOS 自带 `Songti.ttc`、`Hiragino Sans GB.ttc`；Windows 用 `msyh.ttc` / `simhei.ttf`。脚本会按候选表自动找；要指定就 `NING_VOX_FONT=/路径/字体.ttc` 或 `build_video.py --font ...`。

## 3. 豆包语音合成 3.0（路径 A，默认）

### 3.1 一次性开通（约 5 分钟）

平台：火山引擎「豆包语音」新版控制台，项目选 `Default`。

1. 打开开通管理：`https://console.volcengine.com/speech/new/setting/activate?projectName=default`
2. 开通 **语音合成 3.0**（模型 `doubao-seed-tts-3.0`）。
3. 左下「音色库 → 探索」，领取/授权音色 **渊博小叔 3.0**（`multi_male_yuanboxiaoshu_v3_uranus_bigtts`）。
4. 打开 API Key 管理：`https://console.volcengine.com/speech/new/setting/apikeys?projectName=default`，新建并复制 Key。
5. 把 Key 存到本机（云端沙箱就存云端那台机器）：

   ```bash
   mkdir -p ~/.config/doubao-voice && chmod 700 ~/.config/doubao-voice
   printf '%s' '你的Key' > ~/.config/doubao-voice/api_key && chmod 600 ~/.config/doubao-voice/api_key
   ```

   或写进项目 `.env`：`DOUBAO_VOICE_API_KEY=...`。
6. 验证：`python3 scripts/check_env.py --tts-test`，看到「TTS 试合成 OK，时长 x.xx 秒」即通过。

安全约定：Key 不进 git、不写进日志、不在对话里回显、不写进 `制作计划.md`。

### 3.2 Key 查找顺序

1. 环境变量 `DOUBAO_VOICE_API_KEY`
2. 当前目录 `.env`
3. `~/.config/doubao-voice/api_key`

### 3.3 常见报错

| 现象 | 原因 | 处置 |
|---|---|---|
| 401 / invalid api key | Key 错、复制带了空格或引号 | 重新复制，`printf '%s'` 写入，确认无换行 |
| 403 / not activated / service not open | 没开通语音合成 3.0，或项目没选 Default | 回 3.1 第 1–2 步 |
| 音色不存在 / 未授权 | 没领取「渊博小叔 3.0」 | 回 3.1 第 3 步，在音色库领取 |
| `invalid_parameters` 提到 language_code | 请求体传了 `language_code` | 不要传，让服务自动识别中文 |
| 超时 / 429 | 网络抖动或限流 | 等几秒重试；脚本单段最多试 4 次，仍失败就报告用户 |
| 一直不通 | 用户账号/网络问题 | 不卡住：改走路径 B 真人录音或路径 C 无声版，先告知用户 |

## 4. 真人录音（路径 B）

用户没有 TTS 账号、或想用自己的声音时：

1. 等口播稿定稿（确认点 ①）后，把稿子按语气段发用户，请用户按段读：手机录音即可，安静房间，正常讲解语气，**不用追求一字不差**，口误直接重读那一句。
2. 一次录完，按段命名 `01.m4a`、`02.m4a`…（一段一个文件）上传；如果用户只给了一条整段录音，也可以先收下，再按语气段切分对齐（见 `references/narration.md` §真人录音）。
3. 放到 `02-旁白/原始录音/`，跑：

   ```bash
   python3 scripts/assemble_human.py --dir 02-旁白/原始录音 --out-dir 02-旁白 \
     --script 01-口播/口播稿-老王式.txt --total 60
   ```

   脚本会自动转 24k 单声道、裁首尾静音、按 片头/段间/结构/片尾 拼到目标时长，写 `preview-旁白.wav` 和 `manifest.json`。
4. 约定：**以录音为准**，稿子只用于对齐核对；发现口误只标出来问用户要不要重录，不擅自改词；用户认可后复制成 `02-旁白/旁白定稿.wav`。

## 5. 无声字幕版（路径 C）

没有 TTS、也不方便录音时的降级：无旁白，只有 BGM + 字幕 + 画面。

- 先向用户说明：观感更接近默片/信息图视频，信息密度低，完播率通常不如有口播。
- 字幕时间在 `timeline.json` 里按 5.0 字/秒（每段至少 1.8 秒）分配；总时长取字幕结束时间。
- `build_video.py` 不传 `--audio` 也能出片（无声）；要 BGM 就只传 BGM 作为 `--audio`。

## 6. 云端 ↔ 本机文件

- 在云端沙箱做的：图片、音频、成片都在云端；`present_files` 交付会自动生成可下载链接 / 附件。用户指定要放到本机某目录时，说明文件由云端生成后通过链接下载，不要假装已写进本机路径。
- 需要从本机传素材到云端：用当前工具链的文件上传能力（豆包工作里是 `FileBatchUpload` 拿 URL 再在云端下载），或把素材直接贴进对话由云端落盘。