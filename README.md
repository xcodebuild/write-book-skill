# write-book

把任意来源的文字稿写成一本 EPUB 电子书的 skill。

支持的素材来源：YouTube 字幕、播客文字稿、在线文章、课程讲义，或任何可读文本。

---

## 这个 skill 做什么

拿到源材料后，按完整的写书流程执行：

1. 分析源材料，建立主题覆盖图谱，识别可复用的图片/表格/截图等资产
2. 确定书名、章节结构、叙述逻辑（重组源材料的展示顺序为书的阅读顺序）
3. 分批起草 Markdown 书稿，每批保存进度
4. 第一份完整草稿完成后，对照源材料做信息损失审计，补回被压缩的细节
5. 编辑润色：统一术语、理顺过渡、去除转录口语残留
6. 用内置的 talk-normal 规则做表达审查，修掉公式化 AI 措辞，不降低信息密度
7. 导出 EPUB，附封面，用中文文件名

---

## 使用方法

把这个目录复制到你的 Claude Code skills 目录，然后触发它：

```
把 [来源文件/链接] 写成一本关于 [主题] 的电子书
```

或者直接把文字稿内容贴给 Claude，说明你想要一本什么书。

---

## 文件结构

```
write-book/
├── SKILL.md                  # skill 主指令（Claude 读这个）
├── README.md                 # 本文件
├── references/
│   └── checklist-zh.md       # 交付前中文书稿 QA 检查清单
├── scripts/
│   └── export_book.py        # Markdown → EPUB/DOCX 导出脚本（需要 pandoc）
└── agents/
    └── openai.yaml           # OpenAI/OpenClaw agent 接口描述
```

---

## 依赖

- **pandoc**：EPUB 和 DOCX 导出需要。安装：`brew install pandoc`（macOS）或 `apt install pandoc`（Linux）。
- 无其他外部 skill 依赖。talk-normal 规则和所有工作流程均内置在 `SKILL.md` 中。

---

## 默认行为

| 项目 | 默认值 |
|------|--------|
| 书稿语言 | 中文 |
| 主要输出格式 | EPUB |
| 草稿工作格式 | Markdown |
| 书名和文件名 | 中文 |
| EPUB 封面 | 自动生成 |

用户明确说明时可覆盖任何默认值。
