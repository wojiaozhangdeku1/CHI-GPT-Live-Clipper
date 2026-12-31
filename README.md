# CHI-GPT-Live-Clipper

**CHI 直播切片 2.0** 是面向 Windows 的本地直播剪辑工具，适合珠宝试戴、商品特写等固定机位录像。先看截图选款，再按编号精剪。保留原有的原声粗剪功能。

## 从长录像到单条成片

1. 拖入录像，点击「① 截图选品」。程序提取特写并识别附近的短段口播，生成本地「截图选品.html」。这一步不会导出视频。
2. 打开选品页，按时段或关键词筛选，点击图片放大。勾选需要的款式，复制编号并粘贴到软件。也可以手填「002、005」。复制的完整编号带有场次标识，可防止选错录像。
3. 点击「② 按编号精剪」。程序识别所选商品附近的口播，过滤疑似报价和促销，尝试保留试戴展示。成片超过 18 秒且不足 1 分钟，输出 1080 × 1920 MP4 和独立 SRT 字幕。请查看「处理清单.txt」。
4. 对于「待复核」中的条目，核对原片并编辑对应 JSON 的 cuts，每项为 [原片起始秒, 原片结束秒, 字幕文字]。空文字表示静音展示，单段最多 4 秒。保留 recording 和 id，点击「单条补剪」选择修改后的文件。补剪会另建目录。

同款返场可能有多个编号。品名和字幕可能识别错误，价格过滤也可能漏掉口播，画面标价不会打码。发布前请检查画面、原声和字幕。

## 本地处理与 GPT 辅助

选品索引和口播缓存在本机。软件不自动调用 GPT，无需 API 密钥。只把需要判断的片段交给 GPT 复核，可以减少重复查看长录像的开销。实际节省的额度尚未做同条件对比测试。

在允许执行本地命令的 Codex 环境中，可以分两次给出指令。

> 用 CHI 为指定录像生成截图选品页。等我选号，先不要导出视频。

> 只精剪我选的编号，列出待复核项和原因。不要上传整场录像。

## 命令行

安装后在项目目录的 PowerShell 中运行。把示例路径换成实际路径。精剪和补剪各自需要一个尚不存在的输出目录。

```powershell
.\.venv\Scripts\python.exe -X utf8 Windows/direct.py page "直播.mp4" "本地切片\选品"
.\.venv\Scripts\python.exe -X utf8 Windows/direct.py finish "直播.mp4" "本地切片\精剪01" "002、005"
# 如 002 需要复核，修改对应 JSON 后执行
.\.venv\Scripts\python.exe -X utf8 Windows/direct.py review "直播.mp4" "本地切片\补剪02" "本地切片\精剪01\待复核\002.json"
```

## 字幕与配乐

- 默认使用系统微软雅黑加粗斜体。可将有权使用的 Source Han Sans CN Heavy 放到 `preset/fonts/Heavy.otf`。字幕位置和阴影见 `preset/style.ass`。
- 将有权使用的背景音乐放到 `preset/music.mp3` 即可混音。没有配乐时保留口播并校正响度。仓库不附带字体或音乐。
- 在 `preset/珠宝词库.json` 中维护常见识别错误和对应写法。

## Windows 安装

使用 Windows 10 或 11 x64，安装 [Python 3.12](https://www.python.org/downloads/windows/) 和 [FFmpeg](https://ffmpeg.org/download.html)（包含 ffprobe，支持 libass、ebur128 和 libx264）。确保 py -3.12 可用，ffmpeg.exe 和 ffprobe.exe 位于 PATH 或项目的 tools/bin 目录。

1. 下载并解压仓库到可写目录。
2. 阅读下方的依赖与许可说明。双击 setup.cmd 创建本地虚拟环境、安装依赖并下载约 1 GB 的语音模型压缩包。校验通过后仅提取所需文件。首次安装需要联网。
3. 双击 start.cmd。安装完成后，本地分析和导出可离线进行。

视频编码优先使用 NVIDIA NVENC，无法使用时回退到 CPU。语音识别使用 CPU。输出默认位于项目内的「本地切片」文件夹。工程引用原始录像，请保留原文件及路径。可选的「用 OKut 编辑」按钮需要同级的 OKut-MG 便携版，也可在兼容的 OKut Windows 编辑器中手动打开工程。

## 传统粗剪与复核

点击「传统粗剪」进行分析。可勾选「粗剪后自动导出」，或手动选句后点击「导出原声粗剪」。粗剪不加字幕和音乐。需要外部复核时，点击「生成复核资料」，检查后再分享，使用「载入复核」导入结果。此流程的文件与「单条补剪」分开使用。

点选左侧商品，中间预览原片，右侧点击句子试听，勾选保留。红字提示疑似价格，程序会阻止导出这些句子。可以在讲解结束后的合适位置插入两秒静音展示。修改后保存选句。

程序结合近景画面和口播关键词筛选片段，适合固定机位的商品展示。语音误识别可能造成漏价、错款或断句，画面中的价格贴纸也不会自动去除。发布前请检查成片。

### 复核提示词示例

> 按商品检查候选及上下文，去掉报价、优惠、价格对比、闲聊和其他款式。优先保留实物近景和同款试戴。只从原始 cuts 或 context 选择完整的时间与文本三元组，按时间升序排列，不改写文字。保留 source、recording、id、span 及 JSON 结构。每条超过 18 秒且不超过 59.96 秒，无法满足的候选设为 on=false。只返回 JSON 文件。

复核资料可能包含原片绝对路径、口播、人物画面和商品图。仅在有权分享时交给外部服务。识别缓存保存在 cache 目录，请勿提交到公共仓库。

## 代码与许可

- 本项目为非官方独立衍生项目。Windows/okut/ 的工程读写等模块来自 [OAKunO/OKut Windows v0.11.0-windows.1](https://github.com/OAKunO/OKut/tree/v0.11.0-windows.1/Windows)，作者 OAKunO，适用 [MIT 许可](LICENSE-OKut)。
- 新增代码公开展示，作者保留权利。详见 [权利声明](LICENSE)。
- 界面使用 [PySide6](https://doc.qt.io/qtforpython/)，语音使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 和 [SenseVoice](https://github.com/FunAudioLLM/SenseVoice)。模型从上游单独下载，请查阅[模型许可说明](https://github.com/modelscope/FunASR#license)。依赖、模型和 FFmpeg 各自适用其原有许可。
