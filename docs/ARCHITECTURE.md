# ZhiWeave 架构说明

> 版本：0.1，2026-07-19
> 决策：先完成可追溯的最小纵切，再接入 AI 生成、审核和导出。

## 1. 目标与非目标

ZhiWeave 的目标是把教材 PDF 转换成一种可验证的知识资产：节点能回到教材页，关系能解释理由，人工审核可留下记录，已发布图谱可复现并导出 Obsidian。

当前阶段不解决：扫描件 OCR、跨教材 RAG、多用户协同、云同步、复杂图数据库、自动断言“教材内容正确”、全学科公式完美还原。

## 2. 当前纵切

```text
React Web :5173
    │ 统一 JSON envelope
    ▼
FastAPI :8001
    │
    ├── PDF 校验与 PyMuPDF 提取
    ├── SHA-256 去重
    ├── PDF TOC -> Section
    └── 原子 JSON 工件
             │
             ▼
backend/data/textbooks/<sha256>/
```

当前后端是同步、单机、文件工件优先的 API。前端是单页原型，用本地状态切换教材库和审核工作区；工作区里的卡片与关系是界面骨架，不代表已经完成 AI 生成或审核持久化。

## 3. 目录与依赖方向

```text
backend/
├── main.py
├── requirements.txt
├── requirements-dev.txt
├── zhiweave/
│   ├── models.py
│   ├── pdf_extractor.py
│   ├── repository.py
│   ├── router.py
│   └── service.py
├── tests/
└── data/                       # 运行时数据，不提交

web/
├── src/
├── package.json
└── dist/                       # 构建产物，不提交
```

调用方向固定为：

```text
router -> service -> repository / extractor
```

- `router` 处理 HTTP、表单和响应 envelope。
- `service` 编排用例与幂等规则，不知道前端组件。
- `repository` 负责受控路径、原子读写和工件校验，不调用 FastAPI。
- `pdf_extractor` 只接收 PDF 内容并返回领域对象，不读环境变量、不写磁盘。

后续生成器、审核器和导出器作为同级模块加入，不应反向导入路由。

## 4. 当前 API

成功响应统一为：

```json
{"code": 0, "msg": "success", "data": {}}
```

| 方法与路径 | 用途 |
| --- | --- |
| `GET /api/sys_check` | 轻量存活检查 |
| `GET /api/sys_health` | 服务健康检查 |
| `POST /api/textbooks` | 上传并解析 PDF，返回教材与目录 |
| `GET /api/textbooks` | 列出精简教材元数据 |
| `GET /api/textbooks/{id}` | 获取教材和章节详情 |
| `GET /api/textbooks/{id}/pages/{page}` | 获取指定页文本工件 |

错误应使用正确 HTTP 状态码和统一 envelope。API 不返回磁盘绝对路径，客户端不能传入任意文件路径。

## 5. 当前工件

```text
backend/data/textbooks/<source_sha256>/
├── source.pdf
├── manifest.json
├── pages/
│   ├── 0001.json
│   └── 0002.json
└── graphs/
    ├── v0001-<graph_id>.json
    └── latest.json
```

- `textbook_id` 等于源 PDF SHA-256，相同内容重复上传只返回既有教材。
- `manifest.json` 包含教材元数据、文本页统计、OCR 标记和 PDF TOC 章节。
- `PageText` 包含教材 ID、1 起始页码、原始文本和字符数。
- JSON 与源文件使用同目录临时文件加替换方式原子发布；`manifest.json` 最后落盘。
- `graphs/` 只有在图版本实际保存时才创建；当前没有图谱发布 API。

当前上传按块读取并执行 128 MiB 硬上限，但最终仍把内容累积在内存。进入真实教材测试前，需要改为数据根内的流式临时文件，避免并发大 PDF 占满进程内存。

## 6. 领域模型

| 实体 | 当前或目标字段 | 核心约束 |
| --- | --- | --- |
| `Textbook` | 哈希 ID、书名、学科、年级、页数、OCR 标记 | 源文件不可原地覆盖 |
| `PageText` | 教材 ID、页码、文本、字符数 | 必须来自对应源 PDF |
| `Section` | 教材 ID、标题、层级、起止页 | 页码合法；后续允许人工修订 |
| `KnowledgeNode` | 类型、标题、内容、章节、证据、审核状态 | 发布节点必须至少绑定一条证据 |
| `EvidenceSpan` | 页码、原文、字符区间 | 引文必须可在页工件中复现 |
| `Relation` | 源/目标节点、类型、证据、审核状态 | 不允许自环、悬空端点或重复边 |
| `ReviewEvent` | 实体、动作、审核者、备注、时间 | 只追加，不覆盖审核历史 |
| `GraphVersion` | 节点边证据快照、版本、内容哈希 | 已发布版本不可修改 |
| `GenerationRun` | 阶段、输入哈希、模型、状态、错误 | 单阶段可重跑，失败不推倒全书 |

知识节点首期限定为：`concept`、`principle`、`formula`、`example`。

关系首期限定为：

- `part_of`
- `prerequisite_of`
- `explains`
- `example_of`
- `contrasts_with`
- `often_confused_with`

不提供无语义兜底的 `related_to`。无法解释的关系应被拒绝。

## 7. 目标处理链

```text
INGESTED
  -> EXTRACTED
  -> STRUCTURED
  -> NODE_CANDIDATES
  -> RELATION_CANDIDATES
  -> REVIEWING
  -> PUBLISHED
  -> EXPORTED
```

任一阶段可进入 `FAILED` 并从该阶段重跑。扫描件进入 `NEEDS_OCR`，在 OCR 明确接入前停止后续生成。

### 7.1 提取与结构

确定性步骤负责 PDF 哈希、分页、书签和页码。章节分析可结合规则与模型，但人工修订后的章节树是后续生成输入，不允许模型悄悄覆盖。

### 7.2 卡片与证据

模型只生成结构化候选。每个候选包含稳定键、节点类型、内容、置信度、证据页与精确引文。找不到证据的候选不得进入审核队列。

### 7.3 关系与审核

关系生成仅能引用已有节点 ID和有限类型。接受、拒绝和修订均追加 `ReviewEvent`；被拒绝候选不会在普通重跑中无条件复活。

### 7.4 发布与导出

发布动作从 `approved` 实体生成不可变 `GraphVersion`。Obsidian 导出包含全书 MOC、章节 MOC、原子卡片、双链、教材页码和 QA 报告；导出是版本的投影，不是另一套事实来源。

## 8. 可追溯与验收不变量

- 已发布节点来源可追溯率为 100%。
- 已发布关系没有悬空端点、自环或词表外类型。
- 同一源文件重复导入得到相同教材 ID。
- 同一已审核图版本重复导出得到相同内容哈希。
- 公式和例题在首期必须人工对照原页。
- 前端展示“候选/已审核/已发布”，不能只用“AI 已生成”混淆状态。

## 9. 保留、裁剪与延后

| 决策 | 内容 |
| --- | --- |
| 保留 | FastAPI/Pydantic、React/Vite、Markdown/KaTeX/Markmap 思路、原子工件、失败续跑 |
| 裁剪 | 视频下载、Cookie、FFmpeg、ASR、截图、浏览器扩展、平台校验、联网事实核验 |
| 延后 | OCR、RAG、向量库、图数据库、多用户、云同步、桌面端、非 PDF 输入 |

AI SDK 只在知识卡片阶段加入，并通过最小 provider adapter 隔离；当前 requirements 不为未来功能预装重依赖。

## 10. 安全与数据边界

- 只接受 PDF，并同时检查扩展名、Content-Type 与 `%PDF-` 魔数。
- 文件名只作显示，不能参与目录拼接；教材目录只由 64 位十六进制哈希定位。
- 上传大小必须有硬上限，临时文件必须位于数据根内。
- API 只允许本地开发源；公开部署前必须增加身份认证和更严格的 CORS。
- 教材可能受版权保护，默认不上传云端、不提交 Git、不写入公开日志。
- 模型调用接入后，默认只发送必要章节片段，并明确告知用户数据去向。
