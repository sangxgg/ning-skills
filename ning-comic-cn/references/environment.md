# 依赖与环境（跨 agent / 跨电脑）

本 skill 的脚本只依赖 **Python 3 + Pillow**（出图）；解 RAR/7z、PDF 才需要额外工具。在任何新电脑或新 agent 上开工前，先花 1 分钟跑：

```bash
python3 scripts/check_env.py
```

它输出 OS、Python 路径与版本、Pillow、中文字体、解包工具、PDF 渲染能力，并给出「能力小结」。**退出码 0 = 可以出图**；1 = 缺 Pillow 或中文字体。

## 1. 依赖清单

| 依赖 | 用途 | 必需性 | 怎么算就绪 |
|---|---|---|---|
| Python ≥ 3.9 | 跑所有脚本 | 必需 | `python3 --version` |
| Pillow | 出图（make_page / grid_crop / find_blank / shrink / 图片转 JPG） | 必需 | `python3 -c "import PIL"` |
| 中文字体 | 在图上写中文 | 必需 | check_env 能找到，或配置里写 `"font": "字体绝对路径"` |
| bsdtar 或 unzip | 解 CBZ/ZIP | CBZ 素材需要 | `command -v bsdtar` / `unzip` |
| bsdtar / 7z / unrar | 解 CBR/RAR/7z | CBR 素材需要 | `command -v bsdtar` 等 |
| PyMuPDF 或 pdftoppm | PDF 渲染成图 | 只有输入 PDF 才需要 | `python3 -c "import fitz"` 或 `command -v pdftoppm` |

## 2. 用哪套 Python：优先级

1. **当前 agent 自带的运行环境 / 沙箱 Python**（最优）。
   - 豆包工作：Bash 工具里的 `python3` 就是豆包自带沙箱运行时（自带 Pillow，macOS 在 `~/Library/Application Support/Doubao/…/sandbox_runtime/…/bin/python3`）。直接用它，**不碰用户电脑上的系统 Python**，也不会在用户机器上留下 pip 包。
   - 其它 agent（Claude Code、Codex 等）若也有内置执行环境，同理优先用它自己的 `python3`。
2. **作品目录内的独立 venv**（agent 只有系统 Python 时用）：
   ```bash
   python3 -m venv "<作品目录>/中间产物/.venv"
   "<作品目录>/中间产物/.venv/bin/pip" install pillow     # Windows: .venv\Scripts\pip.exe
   ```
   之后所有命令用 `<作品目录>/中间产物/.venv/bin/python`。
3. **用户系统 Python 仅作兜底**，且遵守：不 `pip install --user`、不 `sudo pip`、不升级/卸载/改系统已有包、不覆盖系统 Python。

判断当前 `python3` 是谁：`python3 -c "import sys; print(sys.executable)"`（check_env.py 会打印）。路径里带 sandbox/agent/runtime/`.venv` 字样基本就是隔离环境；`/usr/bin/python3`、`C:\Python3x` 是系统 Python。

## 3. 缺少依赖时：先告诉用户，再决定装不装

缺东西时**不要直接安装**。按这个顺序：

1. 告诉用户：缺什么、为什么需要（影响哪个环节）、准备装到哪（沙箱内 / 作品目录 `.venv` / 系统工具）、大概体积、对系统的影响。
2. 询问是否同意安装（可用选择/确认工具，也可一句话问）。用户拒绝 → 走「降级方案」，不反复请求。
3. 同意后执行对应命令 → 再跑一次 `check_env.py` 确认 → 继续。

| 缺什么 | macOS | Debian/Ubuntu | Fedora | Windows |
|---|---|---|---|---|
| Pillow | 优先用 agent 自带环境；否则 venv 内 `pip install pillow` | 同上 | 同上 | 同上 |
| bsdtar（解 CBR/RAR） | 系统自带 `/usr/bin/bsdtar` | `sudo apt install libarchive-tools` | `sudo dnf install bsdtar` | Win10+ 自带 `tar.exe`（即 bsdtar）；或装 7-Zip 后用 `7z` |
| PDF 渲染 | venv 内 `pip install pymupdf`（推荐，纯 Python 包）或 `brew install poppler` | `pip install pymupdf` 或 `sudo apt install poppler-utils` | `pip install pymupdf` 或 `sudo dnf install poppler-utils` | `pip install pymupdf` |
| 中文字体 | 系统自带冬青黑体/苹方 | `sudo apt install fonts-noto-cjk` 或 `fonts-wqy-microhei` | `sudo dnf install google-noto-sans-cjk-fonts` | 系统自带微软雅黑 |
| 7z / unrar | `brew install p7zip` / `unar` | `sudo apt install p7zip-full unrar`（unrar 在 non-free） | `sudo dnf install p7zip` | 装 7-Zip |

### 降级方案（用户不想装时）

- 没有 Pillow：让用户改用豆包工作（自带），或换一台能跑的环境；不要把出图交给别的工具硬做。
- 没有 bsdtar 解不了 CBR：请用户提供 CBZ/ZIP 版本，或已解好的图片文件夹，或 PDF。
- 没有 PDF 渲染：请用户提供 CBR/CBZ/图片文件夹；或只做纯文本台词 md（不做图上标注）。
- 没有中文字体：请用户给一个字体文件路径，配置里写 `"font"`；或让用户安装字体包。

## 4. 豆包工作 vs 其它 agent

- **豆包工作（Doubao Work）**：先用 `check_env.py` 确认沙箱 `python3` 是否带 Pillow、有没有字体、有没有 bsdtar。都齐就直接开工，**不装任何东西**；缺的解包工具（如 7z）才需要征求同意后在沙箱侧想办法（优先用 Python 包替代，如 `py7zr`/`rarfile` 配 bsdtar，或让用户换 CBZ）。
- **其它 agent**：同样先跑 `check_env.py`，看清 `sys.executable` 是不是系统 Python。是系统 Python 且缺 Pillow → 提议在作品目录建 `.venv`（第 2 节），征得同意后执行；如果对方环境有自带沙箱 Python，优先用它。
- 换电脑后不要假设上次的环境还在：每次开工都重跑 `check_env.py`。

## 5. 收尾要报告

任务结束时用一两句说明：用了哪套 Python（沙箱 / venv / 系统）、是否装了新东西（装了什么、装在哪、多大）、是否留下 `.venv` 复用；若有临时目录已自动清理可一句带过。