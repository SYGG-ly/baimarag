"""测试 RAG 检索功能"""
import os
import sys
from pathlib import Path

_backend_dir = Path(__file__).resolve().parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from dotenv import load_dotenv
load_dotenv()

print("=" * 60)
print("测试 RAG 检索功能")
print("=" * 60)

from rag_utils import retrieve_documents

# 测试查询
test_queries = [
    "什么是RAG？RAG的核心优势是什么？",
    "Milvus支持哪些索引类型？",
    "LangChain如何构建RAG应用？",
    "Python异步编程中async和await的用法",
]

for i, query in enumerate(test_queries, 1):
    print(f"\n[{i}] 查询: {query}")
    print("-" * 50)

    result = retrieve_documents(query, top_k=3)

    docs = result.get("docs", [])
    meta = result.get("meta", {})

    print(f"检索模式: {meta.get('retrieval_mode', 'unknown')}")
    print(f"候选文档数: {meta.get('candidate_count', 0)}")
    print(f"Auto-Merge: {meta.get('auto_merge_applied', False)}")
    print(f"\n返回 {len(docs)} 个结果:")

    for j, doc in enumerate(docs, 1):
        filename = doc.get("filename", "unknown")
        score = doc.get("score", 0)
        text = doc.get("text", "")[:100]
        level = doc.get("chunk_level", 0)

        print(f"\n  [{j}] {filename} (Level {level}, Score: {score:.4f})")
        print(f"      {text}...")

print("\n" + "=" * 60)
print("检索测试完成！")
print("=" * 60)
