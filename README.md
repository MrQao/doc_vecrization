# Local Report RAG

一个从 Markdown 文档出发、在本地完成向量检索和问答的 Python 学习项目。使用 SQLite 保存文档与内容块，BGE 生成中文向量，Chroma 执行相似度检索，LM Studio 调用本地聊天模型生成带来源编号的回答。

代码由逐步学习的脚本整理而来，保留了容易跟读的命令行入口。当前适合个人实验和理解 RAG 流程。

## 工作流程

```text
Markdown 文件
  → 0级文档记录：文件名、路径、SHA-256
  → 1级块：按 ## 标题拆分的小节
  → 2级块：按段落和句末标点组合的文本
  → 本地 BGE 向量 → Chroma

用户问题
  → 根据近期历史补全指代
  → BGE 编码 → Chroma 检索
  → SQLite 取回命中块及前后邻居
  → 按一级块合并并去重
  → LM Studio 生成回答
  → 显示文件、小节行号和块 ID
```

SQLite 中的外键关系是 `documents → parent_chunks → child_chunks`。Chroma 记录以二级块 ID 关联 SQLite，并保存文档 ID 和文件名等元数据。

## 环境

- Python 3.11 或更新版本；已有运行环境使用 Python 3.11。
- 本地向量模型默认 `BAAI/bge-small-zh-v1.5`，512 维。首次需要下载，后续默认只读取缓存。
- LM Studio：加载你自己的聊天模型，在 Developer 页面启动本地 API 服务。默认地址 `http://127.0.0.1:1234/v1`。
- Apple Silicon 优先使用 PyTorch MPS；不可用时回退 CPU。也可用 `--device cpu`。性能取决于模型、硬件和上下文长度。

## 快速开始

### 1 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Windows 用户使用对应的虚拟环境激活方式。`requirements.txt` 固定了本项目已使用的依赖版本，安装时需要网络。

打开 `.env`，将 `RAG_LLM_MODEL` 改成 LM Studio 中聊天模型的真实标识。可以从本地 `/v1/models` 接口查看。它与 BGE 向量模型是两种不同用途的模型。

### 2 查看切分结果

仓库包含自行编写的虚构教学资料 `examples/demo.md`：

```bash
python splitmarkdown.py examples/demo.md --limit 5
```

一级块按精确的 `## ` 标记切分，代码围栏内的标题不作为切分点。

### 3 导入 SQLite

```bash
python import_report.py examples/demo.md
```

数据库不存在时自动创建。相同内容指纹不重复导入；同一路径内容变化时保留旧版本并创建新文档记录。检索使用每个源路径最新的已导入版本。

示例输出形式：

```text
{'document_id': 1, 'parents': 4, 'children': 4, 'oversized': 0, 'status': 'imported'}
```

数字取决于实际文件和切分参数。可通过 `--chunk-chars 300` 调整二级块的字符组合目标；字符数不等于 token 数。

### 4 生成本地向量

首次下载模型：

```bash
python embad_sql.py --download-model
```

模型缓存就绪后：

```bash
python embad_sql.py
```

程序检查“标题加正文”的实际 token 长度，超过模型上限的块会打印并跳过；纯图片路径不生成向量。结果包含 `written`、`skipped`、`removed_stale` 和集合记录总数。后续补齐长块需要重新切分或解析后再入库。

向量入库会清理该集合中不再属于当前 SQLite 活跃文档的记录，因此请让一份 SQLite 数据库对应一个专用 Chroma 集合。不要将这个集合与其他项目共用。

### 5 开始问答

先在 LM Studio 中加载聊天模型、启动 API 服务，然后执行：

```bash
python ask.py --question "新人第一天应该做什么？"
```

交互模式：

```bash
python ask.py
```

- 输入普通文字提问。
- 输入 `clear` 清空本次进程中的历史。
- 输入 `exit` 退出。
- `--verbose` 显示实际交给模型的参考资料。
- `--top-k 3` 设置召回数量。

回答示例形式（具体措辞由本地模型生成）：

```text
新人应先阅读项目手册，再联系主管确认本周任务。[资料1]

[资料1] demo.md > 新人入门
文档 ID：1；一级块 ID：4；二级块：[4]
来源：.../examples/demo.md；小节原文行：...
```

引用编号只建立到实际资料的映射，不代表模型的每句话已经经过独立事实核验。

## 配置

配置来自仓库根目录的 `.env`，已有进程环境变量优先。相对数据路径均以项目根目录解析，不依赖启动时的工作目录。

| 变量 | 默认值或用途 |
| --- | --- |
| `RAG_DB_PATH` | `sqldb/knowledge.db` |
| `RAG_CHROMA_PATH` | `output/chroma_db` |
| `RAG_COLLECTION` | `report_bge_small_zh_v1_5` |
| `RAG_EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` |
| `RAG_LLM_MODEL` | `qwen3.5-9b`，请改为本机聊天模型标识 |
| `LM_STUDIO_BASE_URL` | `http://127.0.0.1:1234/v1` |
| `LM_STUDIO_API_KEY` | 可选，仅用于启用了认证的本地服务 |
| `RAG_HTTP_TIMEOUT` | 可选，秒数；留空不显式设置客户端超时 |

代码不设置聊天输出的 `max_tokens`，仍受 LM Studio 服务端和模型上下文配置约束。如果正文为空，错误会显示结束原因；思考模型可能先耗尽服务端输出预算，需检查 LM Studio 设置。

切换向量模型时，使用新的 `RAG_COLLECTION`，重新生成全部向量。问题与文档必须使用相同的向量模型和编码约定。

## 导入自己的资料

```bash
python import_report.py /path/to/your/report.md
python embad_sql.py
python ask.py
```

当前检索覆盖所有已导入路径的最新版本，尚未提供按文档选择的问答界面。不要同时导入多份内容相互冲突却未说明适用条件的资料，并期待系统自动裁定事实。

### 从旧教学数据库升级

先备份自己的数据库与 Chroma 目录，再用原 Markdown 路径运行 `import_report.py`。如果存在旧版 `report_imports` 记录，程序按原文逐块匹配，将旧一级块关联到0级文档，不删除原来的块。无法完整匹配时事务回滚，可用 `--db /path/to/new.db` 创建新数据库。

手写示例等没有文档归属的旧记录不再进入新版向量索引。完成关联后运行 `embad_sql.py`，将文档元数据同步到 Chroma。

### 可选 PDF 转换

核心流程从 Markdown 开始，不依赖 PDF 服务。`mdnization_full.py` 是可选的 MinerU SDK 转换脚本：

```bash
python -m pip install -r requirements-pdf.txt
# 在本地 .env 配置 MINERU_TOKEN
python mdnization_full.py /path/to/report.pdf --output output/report.md
```

**此可选步骤会将 PDF 上传到 MinerU 服务，不是离线转换。** 只对自己有权上传的文件使用。已持有 Markdown 时直接从导入步骤开始。

`tools/download_reports.py` 保留了从公开公告站点下载报告的研究脚本，运行前阅读其固定年份和批量下载逻辑；它不属于快速开始流程，需要系统提供 `curl`、`pdfinfo`。

## 项目文件

```text
settings.py          环境变量和项目相对路径
splitmarkdown.py     原始块、二级标题切分及预览
import_report.py     建库、文档指纹、内容切分及导入
embad_sql.py         本地向量入库入口，沿用教学阶段文件名
rag.py               编码、检索、邻居扩展、去重和模型调用
ask.py               单次提问和连续追问入口
examples/demo.md     自写虚构示例
mdnization_full.py   可选的远程 PDF 转换
tests/              无网络的核心逻辑测试
```

## 已知限制

- PDF 解析产生的假标题（如 `## 101 项`）还可能切断语义，本版不自动修复版面结构。
- 大型 HTML 表格完整保留，尚未展开合并单元格、验证错列或做表格专用切分；过长块会被跳过。
- 图片仅保留原始资料中的引用，不进行视觉解析或 OCR。
- 二级块的超长单句会按字符数兜底拆分，仍需结合真实问题评估效果。
- 未实现混合检索、重排、权限系统、跨库事务和多用户服务。SQLite 与 Chroma 通过入库步骤同步。
- 文档路径需要保持可访问；数据库不是原始文件的备份。历史对话只保存在当前进程内。
- 邻居扩展暂未按聊天模型 tokenizer 自动管理总预算；大量或长上下文需要配置更合适的检索范围和服务端上下文长度。

## 测试

```bash
python -m unittest discover -s tests -v
```

核心测试只需 `python-dotenv`，不下载模型、不调用 LM Studio、不访问个人数据库。GitHub Actions 运行相同的离线测试。

## 公开仓库内容

仓库仅包含代码、配置占位示例、说明和自写示例。`.env`、实际密钥、SQLite/Chroma 数据、模型权重、第三方报告、解析结果、图片及个人开发环境文件不提交。
