#!/bin/sh
set -eu

rag_root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
rag_cache="$HOME/Library/Caches/course-rag"
rag_state="$HOME/Library/Application Support/Course RAG/LightRAG"
rag_bin=${LIGHTRAG_SERVER_BIN:-"$rag_cache/lightrag/.venv/bin/lightrag-server"}
mkdir -p "$rag_state/course-lectures-index"
cd "$rag_state"

export HOST=127.0.0.1 PORT=9621 WORKERS=1
export WORKING_DIR="$rag_state/course-lectures-index" INPUT_DIR="$rag_root/语料/LightRAG"
export LLM_BINDING=ollama LLM_BINDING_HOST="${LIGHTRAG_OLLAMA_HOST:-http://127.0.0.1:11434}" LLM_MODEL=qwen2.5:7b
export OLLAMA_LLM_NUM_CTX=8192 MAX_TOTAL_TOKENS=6700 LLM_TIMEOUT=240
export TOP_K=5 CHUNK_TOP_K=8 MAX_ENTITY_TOKENS=450 MAX_RELATION_TOKENS=350
export OLLAMA_LLM_TEMPERATURE=0.1 OLLAMA_LLM_NUM_PREDICT=950
export KEYWORD_OLLAMA_LLM_NUM_PREDICT=160 QUERY_OLLAMA_LLM_NUM_PREDICT=450
export EMBEDDING_BINDING=ollama EMBEDDING_BINDING_HOST=http://127.0.0.1:11434
export EMBEDDING_MODEL=bge-m3 EMBEDDING_DIM=1024 EMBEDDING_TOKEN_LIMIT=8192
export SUMMARY_LANGUAGE=Simplified_Chinese CHUNK_SIZE=1450 CHUNK_OVERLAP_SIZE=100
export MAX_GLEANING=0 MAX_EXTRACTION_RECORDS=22 MAX_EXTRACTION_ENTITIES=12
export PROMPT_DIR="$rag_root/prompts" ENTITY_TYPE_PROMPT_FILE=course-entities.yml
export ENTITY_EXTRACTION_USE_JSON=false
export MAX_ASYNC_LLM=1 MAX_PARALLEL_INSERT="${LIGHTRAG_PARALLEL_INSERT:-2}" EMBEDDING_BATCH_NUM=4
export RERANK_BINDING=null ENABLE_LLM_CACHE=false
exec "$rag_bin"
