# CHI-GPT-Live-Clipper

**CHI-GPT-Live-Clipper** 是一款直播切片的粗剪工具。

## GPT + 软件，减少长视频处理的额度消耗

**优化目标：Codex 额度节省 50%～70%**

在支持本地命令执行的环境（如 Codex 桌面端）中，授权后可以让 GPT 直接操作 CHI 的本地分析和导出程序。电脑负责转写整场直播、筛选商品近景、过滤价格话术和编码，GPT 只需复核少量候选片段。相比让 GPT 逐段查看整场直播，这样有机会大幅减少 GPT 额度消耗。

**纯本地运行不调用 GPT。** 使用 GPT 指挥和复核仍会消耗额度，实际节省量取决于候选数量、复核深度和模型，尚未做同条件的额度对比测试。普通网页聊天无法直接操作电脑。

可以在已安装好软件的项目目录中给 Codex 这样的指令：

> 用 CHI 直播切片处理我指定的录像。在本地运行 Windows/jobs.py 的 scan 命令，只抽查候选口播和必要画面，剔除价格、优惠及串款。给保留的候选添加唯一数字 id，用 export 命令导出独立视频和工程。每条超过 18 秒且不超过 60 秒，不加字幕和音乐，不做合集。不要上传整场录像。

## 两种用法

- **本地粗剪**　导入一条录像，点击「开始粗剪」。勾选「分析后自动导出」即可直接生成单条视频。默认保留原声，每条超过 18 秒且最长 60 秒，不添加字幕、音乐或合集。
- **GPT 辅助复核**　勾选候选，点击「生成复核资料」。自行检查生成的内容后，可以交给 GPT 复核。将返回的 JSON 通过「载入复核」导入，再预览和导出。当前版本不自动调用 GPT，也不需要 API 密钥。

## Windows 安装

使用 Windows 10 或 11 x64，安装 [Python 3.12](https://www.python.org/downloads/windows/) 和 [FFmpeg](https://ffmpeg.org/download.html)（包含 ffprobe）。确保 py -3.12 可用，ffmpeg.exe 和 ffprobe.exe 位于 PATH 或项目的 tools/bin 目录。

1. 下载并解压仓库到可写目录。
2. 阅读下方的依赖与许可说明。双击 setup.cmd 创建本地虚拟环境、安装依赖并下载约 1 GB 的语音模型压缩包。校验通过后仅提取所需文件。首次安装需要联网。
3. 双击 start.cmd。安装完成后，本地分析和导出可离线进行。

视频编码优先使用 NVIDIA NVENC，无法使用时回退到 CPU。语音识别使用 CPU。输出默认位于项目内的「本地粗剪」文件夹。工程引用原始录像，请保留原文件及路径。可选的「用 OKut 编辑」按钮需要同级的 OKut-MG 便携版，也可在兼容的 OKut Windows 编辑器中手动打开工程。

## 审片建议

点选左侧商品，中间预览原片，右侧点击句子试听，勾选保留。红字提示疑似价格，程序会阻止导出这些句子。可以在讲解结束后的合适位置插入两秒静音展示。修改后保存选句。

程序结合近景画面和口播关键词筛选片段，适合固定机位的商品展示。语音误识别可能造成漏价、错款或断句，画面中的价格贴纸也不会自动去除。发布前请检查成片。

### 复核提示词示例

> 按商品检查候选及上下文，去掉报价、优惠、价格对比、闲聊和其他款式。优先保留实物近景和同款试戴。只从原始 cuts 或 context 选择完整的时间与文本三元组，按时间升序排列，不改写文字。保留 source、recording、id、span 及 JSON 结构。每条超过 18 秒且不超过 59.96 秒，无法满足的候选设为 on=false。只返回 JSON 文件。

复核资料可能包含原片绝对路径、口播、人物画面和商品图。仅在有权分享时交给外部服务。识别缓存保存在 cache 目录，请勿提交到公共仓库。

## 代码与许可

- 本项目为非官方独立衍生项目。Windows/okut/ 的工程读写等模块来自 [OAKunO/OKut Windows v0.11.0-windows.1](https://github.com/OAKunO/OKut/tree/v0.11.0-windows.1/Windows)，作者 OAKunO，适用 [MIT 许可](LICENSE-OKut)。
- 新增代码公开展示，作者保留权利。详见 [权利声明](LICENSE)。
- 界面使用 [PySide6](https://doc.qt.io/qtforpython/)，语音使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 和 [SenseVoice](https://github.com/FunAudioLLM/SenseVoice)。模型从上游单独下载，请查阅[模型许可说明](https://github.com/modelscope/FunASR#license)。依赖、模型和 FFmpeg 各自适用其原有许可。
