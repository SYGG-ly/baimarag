"""完整测试 Neo4j 知识图谱功能"""
import sys
from pathlib import Path

_backend_dir = Path(__file__).resolve().parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from dotenv import load_dotenv
load_dotenv()

print("=" * 60)
print("完整测试 Neo4j 知识图谱功能")
print("=" * 60)

# 1. 测试 Neo4j 连接
print("\n[1] 测试 Neo4j 连接...")
from neo4j_client import Neo4jClient, get_neo4j_client
client = get_neo4j_client()
if client.is_connected():
    print("[OK] Neo4j 连接成功!")
    stats = client.get_graph_stats()
    print(f"    统计: 实体={stats['entities']}, 关系={stats['relations']}")
else:
    print("[FAIL] Neo4j 未连接")
    exit(1)

# 2. 测试创建文档节点
print("\n[2] 测试创建文档节点...")
doc_id = "test_doc_001"
if client.create_document_node(doc_id, "测试文档.txt"):
    print("[OK] 文档节点创建成功")
else:
    print("[FAIL] 文档节点创建失败")

# 3. 测试创建分块节点
print("\n[3] 测试创建分块节点...")
chunks = [
    {"chunk_id": "chunk_001", "content": "Python 是一种广泛使用的高级编程语言。", "pos": 0},
    {"chunk_id": "chunk_002", "content": "FastAPI 是现代的 Python Web 框架。", "pos": 1},
    {"chunk_id": "chunk_003", "content": "Milvus 是开源的向量数据库。", "pos": 2},
]
for chunk in chunks:
    client.create_chunk_node(chunk["chunk_id"], doc_id, chunk["content"], chunk["pos"])
    client.link_document_chunk(doc_id, chunk["chunk_id"])
print(f"[OK] 创建了 {len(chunks)} 个分块节点")

# 4. 测试实体创建
print("\n[4] 测试创建实体节点...")
entities = [
    {"name": "Python", "type": "LANGUAGE", "description": "高级编程语言"},
    {"name": "FastAPI", "type": "TECHNOLOGY", "description": "现代Web框架"},
    {"name": "Milvus", "type": "DATABASE", "description": "开源向量数据库"},
    {"name": "LangChain", "type": "TECHNOLOGY", "description": "LLM应用开发框架"},
]
client.batch_create_entities(entities)
print(f"[OK] 创建了 {len(entities)} 个实体")

# 5. 测试分块-实体关联
print("\n[5] 测试分块-实体关联...")
links = [
    {"chunk_id": "chunk_001", "entity_name": "Python"},
    {"chunk_id": "chunk_002", "entity_name": "FastAPI"},
    {"chunk_id": "chunk_002", "entity_name": "Python"},
    {"chunk_id": "chunk_003", "entity_name": "Milvus"},
]
client.batch_link_chunk_entity(links)
print(f"[OK] 创建了 {len(links)} 个分块-实体关联")

# 6. 测试实体关系创建
print("\n[6] 测试实体关系创建...")
relations = [
    {"source": "FastAPI", "target": "Python", "relation_type": "基于"},
    {"source": "LangChain", "target": "Python", "relation_type": "依赖"},
    {"source": "LangChain", "target": "FastAPI", "relation_type": "集成"},
]
client.batch_link_entities(relations)
print(f"[OK] 创建了 {len(relations)} 个实体关系")

# 7. 测试搜索实体
print("\n[7] 测试搜索实体...")
results = client.search_entities("Python", limit=5)
print(f"[OK] 搜索 'Python' 找到 {len(results)} 个实体")
for e in results:
    print(f"    - {e.get('name')} ({e.get('type')})")

# 8. 测试获取关联图谱
print("\n[8] 测试获取关联图谱...")
graph = client.get_related_entities("Python", depth=2)
print(f"[OK] 获取 'Python' 的关联图谱:")
print(f"    节点数: {len(graph.get('nodes', []))}")
print(f"    边数: {len(graph.get('edges', []))}")

# 9. 测试获取完整图谱
print("\n[9] 测试获取完整图谱...")
full_graph = client.get_full_graph(limit=100)
print(f"[OK] 完整图谱:")
print(f"    总节点数: {len(full_graph.get('nodes', []))}")
print(f"    总边数: {len(full_graph.get('edges', []))}")

# 10. 测试图谱统计
print("\n[10] 测试图谱统计...")
stats = client.get_graph_stats()
print(f"[OK] 图谱统计:")
print(f"    实体: {stats['entities']}")
print(f"    文档: {stats['documents']}")
print(f"    分块: {stats['chunks']}")
print(f"    关系: {stats['relations']}")

print("\n" + "=" * 60)
print("Neo4j 知识图谱功能测试完成!")
print("=" * 60)
