"""Record actual answers, backend timings, and citations for the coursework."""

import argparse
import json
import time
import uuid
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parent
QUESTIONS = json.loads((ROOT / "测试题.json").read_text(encoding="utf-8"))
EVIDENCE = ROOT / "实验记录"
CONFIG = Path.home() / ".config" / "course-rag"
DIFY = "http://127.0.0.1:8088"
LIGHTRAG = "http://127.0.0.1:9621"
PROMPT = (
    "用简体中文简洁回答。仅以检索到的课程讲义为依据，标明对应讲义和证据。"
    "如果证据无法回答问题，回答‘知识库资料未提供’，不要将无关日期或事实当作答案。"
)
GRAPH_QUESTIONS = tuple(
    {"id": f"Q{index}", "question": question}
    for index, question in enumerate((
        "SOM 找到最匹配单元后，会更新哪些神经元的权重？",
        "为什么语义分割中可以用空洞卷积替换部分下采样？",
        "Word2Vec、GloVe 和 FastText 如何处理未登录词？",
        "《第一章导言》提到标准 RNN 处理长句时有什么困难？结合第 14 章说明 LSTM 的遗忘门如何缓解这个问题。",
        "本次作业的提交截止日期是什么？",
    ), start=1)
)


def save_json(name, data):
    EVIDENCE.mkdir(exist_ok=True)
    destination = EVIDENCE / f"{name}.json"
    pending = destination.with_suffix(".tmp")
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pending.replace(destination)


def lightrag_query(question, mode):
    response = requests.post(
        f"{LIGHTRAG}/query",
        json={
            "query": question, "mode": mode, "top_k": 5, "chunk_top_k": 8,
            "enable_rerank": False, "include_references": True, "include_chunk_content": True,
            "user_prompt": PROMPT,
        },
        timeout=280,
    )
    response.raise_for_status()
    data = response.json()
    return {"answer": data["response"], "references": data.get("references") or []}


def compare_retrieval():
    results = []
    parameters = {
        "top_k": 5, "chunk_top_k": 8, "max_total_tokens": 6700,
        "max_entity_tokens": 450, "max_relation_tokens": 350,
        "enable_rerank": False, "include_references": True,
    }
    for item in GRAPH_QUESTIONS:
        for mode in ("naive", "mix"):
            started = time.monotonic()
            response = requests.post(
                f"{LIGHTRAG}/query/data",
                json={"query": item["question"], "mode": mode, **parameters},
                timeout=280,
            )
            response.raise_for_status()
            result = response.json()
            data = result.get("data") or {}
            counts = {key: len(data.get(key) or []) for key in ("entities", "relationships", "chunks")}
            elapsed = round(time.monotonic() - started, 2)
            results.append({**item, "mode": mode, "parameters": parameters, "seconds": elapsed, "counts": counts, **result})
            save_json("LightRAG-调优后检索对照", results)
            print(item["id"], mode, elapsed, counts, flush=True)


def dify_query(question, token):
    response = requests.post(
        f"{DIFY}/v1/chat-messages",
        headers={"Authorization": f"Bearer {token}"},
        json={"inputs": {}, "query": question, "response_mode": "blocking", "user": f"rag-{uuid.uuid4()}"},
        timeout=300,
    )
    response.raise_for_status()
    data = response.json()
    return {
        "answer": data["answer"],
        "references": data.get("metadata", {}).get("retriever_resources", []),
        "message_id": data.get("message_id"),
    }


def run_questions(name, query, questions=QUESTIONS):
    results = []
    for item in questions:
        started = time.monotonic()
        result = query(item["question"])
        results.append({**item, **result, "seconds": round(time.monotonic() - started, 2)})
        save_json(name, results)
        print(item["id"], results[-1]["seconds"], len(result["references"]), flush=True)


def index_lightrag():
    def status():
        response = requests.get(f"{LIGHTRAG}/documents/status_counts", timeout=10)
        response.raise_for_status()
        return response.json().get("status_counts", {})

    current = status()
    input_dir = ROOT / "语料" / "LightRAG"
    expected = len({path.name for path in input_dir.rglob("*.md")})
    if not expected:
        raise RuntimeError("尚未生成 LightRAG 讲义语料。")
    health = requests.get(f"{LIGHTRAG}/health", timeout=10)
    health.raise_for_status()
    if current.get("processed", 0) < expected and not health.json().get("pipeline_active"):
        response = requests.post(f"{LIGHTRAG}/documents/scan", timeout=30)
        response.raise_for_status()
        print(response.json(), flush=True)
    deadline = time.monotonic() + 5400
    while time.monotonic() < deadline:
        current = status()
        if current.get("processed", 0) == expected:
            health = requests.get(f"{LIGHTRAG}/health", timeout=10)
            health.raise_for_status()
            if not health.json().get("pipeline_active"):
                save_json("LightRAG-索引状态", current)
                print(current, flush=True)
                return
        if current.get("failed", 0) and not any(current.get(key, 0) for key in ("pending", "parsing", "analyzing", "processing")):
            raise RuntimeError(f"LightRAG documents failed to index: {current}")
        time.sleep(20)
    raise TimeoutError(f"LightRAG indexing incomplete: {current}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", choices=("index", "compare", "mix", "naive", "cloud", "local", "graph"))
    args = parser.parse_args()
    if args.run == "index":
        index_lightrag()
    elif args.run == "compare":
        compare_retrieval()
    elif args.run in {"mix", "naive"}:
        run_questions(f"LightRAG-{args.run}", lambda question: lightrag_query(question, args.run), GRAPH_QUESTIONS)
    else:
        token = (CONFIG / f"dify-{args.run}.key").read_text(encoding="utf-8").strip()
        run_questions(f"Dify-{args.run}", lambda question: dify_query(question, token))


if __name__ == "__main__":
    main()
