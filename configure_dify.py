"""Provision the coursework apps in the separate local Dify instance."""

import argparse
import base64
import json
import os
import secrets
import time

import requests

from experiment import CONFIG, DIFY, PROMPT, ROOT, save_json


OLLAMA = "langgenius/ollama/ollama"
DEEPSEEK = "langgenius/deepseek/deepseek"
HOST_OLLAMA = "http://host.docker.internal:11434"
DATASET = "人工智能原理课程讲义"
EMAIL = "course-rag@example.org"
TOOL_NAME = "CourseLightRAG"
NAMES = {"cloud": "作业4 · 云端 DeepSeek", "local": "作业4 · 本地 Ollama", "graph": "作业4 · LightRAG 图谱问答"}


def secret_file(name, value):
    CONFIG.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = CONFIG / name
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value + "\n")
    return path


class Console:
    def __init__(self):
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers["Origin"] = DIFY

    def call(self, method, path, **kwargs):
        response = self.session.request(method, f"{DIFY}/console/api{path}", timeout=75, **kwargs)
        if not response.ok:
            data = response.json() if "json" in response.headers.get("content-type", "") else {}
            # Report only the status and code. Provider errors can contain secrets.
            raise RuntimeError(f"{method} {path}: {response.status_code} {data.get('code', '')}")
        if not response.content:
            return None
        return response.json()

    def login(self):
        step = self.call("GET", "/setup")["step"]
        password_path = CONFIG / "dify-admin.password"
        if step != "finished":
            if not password_path.exists():
                secret_file(password_path.name, "RaG7!" + secrets.token_urlsafe(16))
            self.call("POST", "/setup", json={
                "email": EMAIL, "name": "课程 RAG 实验", "password": password_path.read_text().strip(), "language": "zh-Hans",
            })
        encoded = base64.b64encode(password_path.read_bytes().strip()).decode()
        self.call("POST", "/login", json={"email": EMAIL, "password": encoded, "remember_me": False})
        for cookie in self.session.cookies:
            if cookie.name.endswith("csrf_token"):
                self.session.headers["X-CSRF-Token"] = cookie.value
                break

    def ensure_plugin(self, slug):
        provider = f"langgenius/{slug}/{slug}"
        path = "/workspaces/current/model-providers"

        def installed():
            return any(item["provider"] == provider for item in self.call("GET", path)["data"])

        if installed():
            return
        marketplace = requests.get(f"https://marketplace.dify.ai/api/v1/plugins/langgenius/{slug}",
                                   headers={"User-Agent": "curl/8.7.1"}, timeout=20)
        marketplace.raise_for_status()
        package = marketplace.json()["data"]["plugin"]["latest_package_identifier"]
        self.call("POST", "/workspaces/current/plugin/install/marketplace", json={"plugin_unique_identifiers": [package]})
        for _ in range(75):
            time.sleep(4)
            if installed():
                print(f"插件已安装 {slug}", flush=True)
                return
        raise TimeoutError(f"Dify plugin is unavailable: {slug}")

    def ensure_ollama(self, name, model_type):
        route = f"/workspaces/current/model-providers/{OLLAMA}/models"
        models = self.call("GET", route)["data"]
        if any(item.get("model") == name for item in models):
            return
        credentials = {"base_url": HOST_OLLAMA, "context_size": "8192"}
        if model_type == "llm":
            credentials.update(mode="chat", max_tokens="1800", support_vision="no", support_function_call="no")
        self.call("POST", route + "/credentials", json={"model": name, "model_type": model_type, "credentials": credentials})

    def ensure_deepseek(self):
        route = f"/workspaces/current/model-providers/{DEEPSEEK}/credentials"
        current = self.call("GET", route).get("credentials")
        if not current:
            self.call("POST", route, json={"credentials": {"api_key": (CONFIG / "deepseek.key").read_text().strip()}})

    def add_dataset(self):
        datasets = self.call("GET", "/datasets", params={"keyword": DATASET, "page": 1, "limit": 20})["data"]
        dataset = next((item for item in datasets if item["name"] == DATASET), None)
        if dataset is None:
            dataset = self.call("POST", "/datasets", json={"name": DATASET, "indexing_technique": "high_quality"})
        dataset_id = dataset["id"]
        route = f"/datasets/{dataset_id}/documents"
        existing = self.call("GET", route, params={"limit": 20})["data"]
        names = {item["name"] for item in existing}
        files = []
        for path in sorted((ROOT / "语料" / "PDF").glob("*.pdf")):
            if path.name not in names:
                with path.open("rb") as file:
                    files.append(self.call("POST", "/files/upload", files={"file": (path.name, file, "application/pdf")})["id"])
        if files:
            self.call("POST", route, json={
                "indexing_technique": "high_quality", "doc_form": "text_model", "doc_language": "Chinese",
                "data_source": {"info_list": {"data_source_type": "upload_file", "file_info_list": {"file_ids": files}}},
                "process_rule": {"mode": "custom", "rules": {
                    "pre_processing_rules": [{"id": "remove_extra_spaces", "enabled": True}, {"id": "remove_urls_emails", "enabled": False}],
                    "segmentation": {"separator": "\n\n", "max_tokens": 550, "chunk_overlap": 80},
                }},
                "embedding_model": "bge-m3", "embedding_model_provider": OLLAMA,
                "retrieval_model": {"search_method": "semantic_search", "reranking_enable": False, "top_k": 5, "score_threshold_enabled": False},
            })
        for _ in range(100):
            documents = self.call("GET", route, params={"limit": 20})["data"]
            if len(documents) == 3 and all(doc["indexing_status"] == "completed" for doc in documents):
                save_json("Dify-索引状态", {"dataset": dataset_id, "documents": documents})
                return dataset_id
            if any(doc["indexing_status"] == "error" for doc in documents):
                save_json("Dify-索引异常", documents)
                raise RuntimeError("Dify document failed to index")
            time.sleep(4)
        raise TimeoutError("Dify indexing incomplete")

    def ensure_app(self, stage, mode):
        apps = self.call("GET", "/apps", params={"page": 1, "limit": 50})["data"]
        found = next((app for app in apps if app["name"] == NAMES[stage] and app["mode"] == mode), None)
        if found is None:
            found = self.call("POST", "/apps", json={"name": NAMES[stage], "mode": mode, "icon": "📚", "icon_type": "emoji"})
        return found["id"]

    def ensure_api_key(self, stage, app):
        filename = f"dify-{stage}.key"
        if not (CONFIG / filename).is_file():
            value = self.call("POST", f"/apps/{app}/api-keys")["token"]
            secret_file(filename, value)

    def configure_simple_app(self, stage, dataset):
        provider, model = (DEEPSEEK, "deepseek-flash") if stage == "cloud" else (OLLAMA, "deepseek-r1:7b")
        app = self.ensure_app(stage, "chat")
        self.call("POST", f"/apps/{app}/model-config", json={
            "prompt_type": "simple", "pre_prompt": PROMPT, "user_input_form": [],
            "model": {"provider": provider, "name": model, "mode": "chat", "completion_params": {"temperature": 0.2}},
            "dataset_configs": {"retrieval_model": "multiple", "top_k": 5, "score_threshold_enabled": False,
                                "reranking_enable": False, "datasets": {"datasets": [{"dataset": {"enabled": True, "id": dataset}}]}},
            "retriever_resource": {"enabled": True},
        })
        self.ensure_api_key(stage, app)
        print(f"{stage}: {DIFY}/app/{app}/configuration", flush=True)
        return app

    def configure_graph(self):
        tool_path = "/workspaces/current/tool-providers"

        def provider_id():
            tools = self.call("GET", tool_path, params={"type": "api"})
            return next((item["id"] for item in tools if item["name"] == TOOL_NAME), None)

        tool_id = provider_id()
        if tool_id is None:
            schema = (ROOT / "LightRAG.openapi.json").read_text(encoding="utf-8")
            self.call("POST", "/workspaces/current/tool-provider/api/add", json={
                "provider": TOOL_NAME, "schema_type": "openapi", "schema": schema,
                "credentials": {"auth_type": "none"}, "icon": {"content": "🕸️", "background": "#E4F5F0"},
            })
            tool_id = provider_id()
        if tool_id is None:
            raise RuntimeError("LightRAG tool was not listed")
        app = self.ensure_app("graph", "advanced-chat")
        path = f"/apps/{app}/workflows"
        nodes, edges = graph_definition(tool_id)
        response = self.session.get(f"{DIFY}/console/api{path}/draft", timeout=30)
        if response.status_code != 404:
            response.raise_for_status()
        current = response.json() if response.ok else {}
        draft = {"graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.9}}, "features": {}}
        if current.get("hash"):
            draft["hash"] = current["hash"]
        self.call("POST", path + "/draft", json=draft)
        self.call("POST", path + "/publish", json={})
        self.ensure_api_key("graph", app)
        print(f"graph: {DIFY}/app/{app}/workflow", flush=True)
        return app


def graph_definition(tool_id):
    formatter = """def main(data):
    import json
    if isinstance(data, str):
        data = json.loads(data)
    result = data[0] if isinstance(data, list) and data else data
    answer = result.get('response', '') if isinstance(result, dict) else ''
    if not answer or '[no-context]' in answer or answer.lstrip().startswith('知识库资料未提供'):
        return {'answer': '知识库资料未提供。'}
    references = result.get('references', []) or []
    names = list(dict.fromkeys(ref.get('file_path', '').split('/')[-1] for ref in references))
    names = [name for name in names if name]
    if names:
        answer += '\\n\\n**检索来源**\\n' + '\\n'.join('- ' + name for name in names)
    return {'answer': answer}
"""
    steps = [
        ("start", "start", "提问", {"variables": []}),
        ("retrieve", "tool", "调用 LightRAG", {
            "provider_id": tool_id, "provider_type": "api", "provider_name": TOOL_NAME,
            "tool_name": "queryCourseGraph", "tool_label": "LightRAG 图谱问答", "tool_configurations": {},
            "tool_parameters": {
                "query": {"type": "mixed", "value": "{{#sys.query#}}"},
                **{key: {"type": "constant", "value": value} for key, value in {
                    "mode": "mix", "top_k": 5, "chunk_top_k": 8, "enable_rerank": False,
                    "include_references": True, "include_chunk_content": False, "user_prompt": PROMPT,
                }.items()},
            },
            "error_strategy": "fail-branch",
        }),
        ("format", "code", "整理回答和来源", {"code": formatter, "code_language": "python3",
            "variables": [{"variable": "data", "value_selector": ["retrieve", "json"]}],
            "outputs": {"answer": {"type": "string", "children": None}}}),
        ("answer", "answer", "展示回答", {"answer": "{{#format.answer#}}", "variables": []}),
        ("unavailable", "answer", "服务暂不可用", {"answer": "LightRAG 调用失败。请提交完整的课程问题，或稍后重试。", "variables": []}),
    ]
    nodes = []
    for index, (node_id, kind, title, fields) in enumerate(steps):
        position = {"x": 20 + 285 * (2 if index == 4 else index), "y": 260 if index == 4 else 80}
        nodes.append({"id": node_id, "type": "custom", "position": position, "positionAbsolute": position,
                      "sourcePosition": "right", "targetPosition": "left", "width": 244, "height": 80,
                      "data": {"type": kind, "title": title, "desc": "", **fields}})
    kinds = {node_id: kind for node_id, kind, _, _ in steps}
    edges = [
        {"id": f"{source}-{target}", "source": source, "target": target, "type": "custom",
         "sourceHandle": handle, "targetHandle": "target", "data": {"sourceType": kinds[source], "targetType": kinds[target]}}
        for source, target, handle in (
            ("start", "retrieve", "source"), ("retrieve", "format", "source"), ("format", "answer", "source"),
            ("retrieve", "unavailable", "fail-branch"),
        )
    ]
    return nodes, edges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("plugins", "cloud", "local", "graph"))
    stage = parser.parse_args().stage
    console = Console()
    console.login()
    if stage == "plugins":
        console.ensure_plugin("deepseek")
        console.ensure_plugin("ollama")
        console.ensure_deepseek()
    elif stage == "graph":
        console.configure_graph()
    else:
        console.ensure_ollama("bge-m3", "text-embedding")
        dataset = console.add_dataset()
        if stage == "local":
            console.ensure_ollama("deepseek-r1:7b", "llm")
        console.configure_simple_app(stage, dataset)


if __name__ == "__main__":
    main()
