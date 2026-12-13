# AI Homework 3 · 课程知识问答系统

国科大《人工智能原理》课程作业。项目用五份课程讲义搭建三层 RAG 问答系统。用户在 Dify 中提问，系统从讲义检索相关内容，再生成回答并列出来源。五份讲义包括第一章导言和第 12 至 15 章，共 94 页。

## 三层实现

| 实验层 | 实现 |
| --- | --- |
| 第一层 · 云端问答 | Dify 使用 `bge-m3` 对讲义建立向量索引，检索相关段落后调用云端 `deepseek-flash` 生成答案。 |
| 第二层 · 本地问答 | 复用 Dify 知识库和检索配置，将生成模型换为 Ollama 上的 `deepseek-r1:7b`，用同一批题目比较回答与引用。 |
| 第三层 · 知识图谱问答 | LightRAG 使用 `bge-m3` 建立向量索引，用 Ollama 上的 `qwen2.5:7b` 抽取实体、关系并生成回答。Dify 通过 Swagger 工具调用 LightRAG，负责用户输入、结果展示和异常提示。 |

LightRAG 将讲义切分为 50 个文本块，保留讲义名称和原 PDF 页码。经过同义实体合并和关系校对，[全量知识图谱](第三层截图/22-LightRAG全量知识图谱.png)包含 570 个节点和 432 条边。

实验用相同题目比较纯向量检索（`Naive`）和图谱混合检索（`Mix`）。在 RNN 长句与 LSTM 遗忘门的跨讲义题中，纯向量检索找到了第 14 章，调优后的混合检索找到了第 14 章和《第一章导言》。资料外题用于检查系统能否在证据不足时明确提示。

## 实验报告和证据

- [实验报告](作业4-RAG知识问答系统实验报告.md)记录三层部署流程、检索参数、知识图谱校对和问答结果。文件名沿用原报告。
- [实验记录](实验记录)保留调优前后的检索结果、实际引文和 Dify 预览回答。
- [五份课程讲义](语料/PDF)是三层实验共用的知识源。
- [Swagger API 定义](LightRAG.openapi.json)和[第三层 Chatflow 备份](第三层-LightRAG-Chatflow.yml)记录 Dify 与 LightRAG 的连接配置。

## 复现实验

前两层的知识库、模型接入和 Chatflow 编排见实验报告。复现第三层时，先准备 Dify、LightRAG 和 Ollama，并在 Ollama 中加载 `bge-m3` 和 `qwen2.5:7b`。用已安装 `pypdf` 和 `requests` 的 Python 环境从仓库根目录运行以下命令。

```bash
python3 prepare_corpus.py --lightrag
sh run_lightrag.sh
```

如果 LightRAG 安装在其他目录，启动前用 `LIGHTRAG_SERVER_BIN` 指定 `lightrag-server` 的路径。服务启动后，在 LightRAG 的「文档」页扫描并建立索引。要复现最终图谱，按报告完成实体合并和关系补录，再在另一个终端运行 `python3 experiment.py compare` 比较两种检索模式。

在 Dify 中导入 Swagger API 定义和 Chatflow 备份，将工具节点绑定到当前工作空间的 LightRAG 工具，随后在「预览」中可以测试问答。
