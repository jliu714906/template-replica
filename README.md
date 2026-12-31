# Template Replica V4

用于同款套剪、生活 Vlog、照片短片及 Office 模板换文的 Agent Skill。把整个目录放在支持 Agent Skills 的宿主技能目录下，目录名为 template-replica。入口为 [SKILL.md](SKILL.md)。

## 可以直接对助手说

> 把这组照片和随手拍剪成小红书日常视频。保留泡茶的声音，配一段自然的普通话旁白。

> 保留上一版，只把第三个镜头换成窗外的雨。字幕改成淡黄色。

## 本地运行

需要 Python 3.9+、FFmpeg 和 ffprobe。FFmpeg 需要支持 libx264，烧录字幕还需 libass 和中文字体。进入技能目录，使用独立 Python 环境。

```bash
python -m pip install -r requirements.txt
python scripts/project.py init media draft.json --platform 小红书 --smart
python scripts/project.py render draft.json v1
python scripts/project.py init other next.json --style v1/style.json
```

media 和 other 是素材目录，放入 MP4、MOV、MKV、M4V、WebM、JPEG、PNG 或 WebP。默认按文件名自然排序。--smart 用三个采样点的亮度、边缘与对比度选择入点，用九宫格色差筛相似镜头并将最高分片段提前。它可能漏掉重要画面，原文件始终保留。照片使用轻微推近。预设支持小红书、抖音、快手、视频号和 B站，可直接调整 size。

### 工程字段

路径相对于 JSON 文件。只打开可信工程。修改前复制 JSON，渲染到未占用的新目录。

| 字段 | 用途 |
| --- | --- |
| shots | 有序镜头。file 是源文件，offset 为入点秒数，seconds 为时长，focus 从 0 到 1 控制水平裁切 |
| style | size 为宽高，saturation 控制饱和度，fade 为每镜淡入淡出秒数，ambient 为原声音量比例，默认静音 |
| style.font 和 style.color | 字幕字体与六位 RGB 颜色 |
| voice_file 和 srt | 独立旁白及 UTF-8 字幕文件。空字符串表示关闭 |
| title、caption、tags、cover | 发布稿及封面镜头编号，从 1 开始 |

输出 video.mp4、cover.jpg、发布.md、style.json、report.json 以及使用的字幕。旁白触发现场声压低，超长不超过 8% 时自动加速，超过则提示调整。调整语速后需复核字幕时间。缓存存于工程旁的 .replica-cache，包含原画和声音，可按需清理。缓存按路径、文件大小、修改时间和镜头参数复用。修改字幕仍需重新编码最终输出。

脚本可离线执行剪辑。语义判断、文案、错字检查及个性化建议由运行技能的助手负责。新语音依赖宿主可调用的 Sound。JSON 为本工具的工程格式。既有参考套剪和批量工作流使用独立的 template.json 与 edit.json，命令见 SKILL.md。

## 回归测试

```bash
python -m pip install python-docx python-pptx openpyxl
python scripts/test_replica.py
bash scripts/test_video.sh
bash scripts/test_daily.sh
bash scripts/test_project.sh
```

自动测试使用合成素材和测试音，未调用付费生成服务。
