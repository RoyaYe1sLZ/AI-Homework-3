# AI Homework 3 · 课程知识问答系统

国科大人工智能原理课程作业。用五份课程讲义搭建三层 RAG 问答系统，并比较纯向量检索与图谱混合检索。

| 实验层 | 实现 |
| --- | --- |
| 第一层 | Dify 检索讲义，调用云端 DeepSeek 生成答案 |
| 第二层 | 复用 Dify 知识库，通过 Ollama 调用本地 DeepSeek |
| 第三层 | 用 LightRAG 创建知识图谱和向量索引，通过 Swagger API 接入 Dify |

## 实验报告和证据

- [Markdown 实验报告](作业4-RAG知识问答系统实验报告.md)，包括完整工作流、知识图谱、检索对照和问答截图。文件名沿用原报告。
- [实验记录](实验记录)，包括检索参数、实际召回结果和 Dify 预览回答。
- [五份实验讲义](语料/PDF)，共 94 页。图谱整理后有 570 个节点和 432 条边。
- [LightRAG 工具定义](LightRAG.openapi.json)与[第三层 Chatflow 备份](第三层-LightRAG-Chatflow.yml)。将 Chatflow 导入其他 Dify 工作空间时，应重新绑定该空间的自定义工具。

## 复现实验

按实验报告启动 Dify、Ollama 和 LightRAG。在 Ollama 中准备 `bge-m3` 和 `qwen2.5:7b`，并在运行 Python 脚本的环境中安装 `pypdf` 和 `requests`。从仓库根目录生成逐页文本，然后启动 LightRAG。

```bash
python3 prepare_corpus.py --lightrag
sh run_lightrag.sh
```

启动脚本沿用实验机器的 LightRAG 安装路径。若安装在其他位置，启动时将 `LIGHTRAG_SERVER_BIN` 设为 `lightrag-server` 的实际路径。服务启动后，在 LightRAG 的「文档」页扫描语料。建库完成后执行 `python3 experiment.py compare` 可复测两种检索模式。报告中的同义实体合并与关系补录是建库后的人工校对步骤。
