"""架构连通性测试脚本"""
import os
import sys
from pathlib import Path

# 添加 backend 到路径
_backend_dir = Path(__file__).resolve().parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from dotenv import load_dotenv
load_dotenv()

print("=" * 60)
print("[测试] RAG 架构连通性测试")
print("=" * 60)

# 1. 测试环境变量
print("\n[完成] [1/7] 检查环境变量...")
env_vars = {
    "DEEPSEEK_API_KEY": "DeepSeek API密钥",
    "DEEPSEEK_API_URL": "DeepSeek API地址",
    "MODEL": "模型名称",
    "MILVUS_HOST": "Milvus主机",
    "MILVUS_PORT": "Milvus端口",
    "SILICON_FLOW_API_KEY": "Silicon Flow API密钥",
    "EMBEDDING_PROVIDER": "嵌入服务提供商",
}
for key, name in env_vars.items():
    value = os.getenv(key)
    status = "[OK] 已配置" if value else "[FAIL] 未配置"
    print(f"  {name} ({key}): {status}")

# 2. 测试 Milvus 连接
print("\n[完成] [2/7] 测试 Milvus 连接...")
try:
    from pymilvus import MilvusClient
    host = os.getenv("MILVUS_HOST", "localhost")
    port = os.getenv("MILVUS_PORT", "19530")
    client = MilvusClient(uri=f"http://{host}:{port}")
    collections = client.list_collections()
    print(f"  [OK] Milvus 连接成功！")
    print(f"  [OK] 发现 {len(collections)} 个集合: {collections}")
except Exception as e:
    print(f"  [FAIL] Milvus 连接失败: {e}")

# 3. 测试 Embedding 服务
print("\n[完成] [3/7] 测试 Embedding 服务...")
try:
    from embedding import EmbeddingService
    emb_service = EmbeddingService()
    
    # 先用现有数据拟合语料库
    test_texts = ["这是一个测试文本", "RAG检索系统测试"]
    emb_service.fit_corpus(test_texts)
    
    # 测试密集向量生成
    dense_embs = emb_service.get_embeddings(test_texts)
    print(f"  [OK] 密集向量生成成功！维度: {len(dense_embs[0])}")
    
    # 测试稀疏向量生成
    sparse_emb = emb_service.get_sparse_embedding("这是一个测试")
    print(f"  [OK] 稀疏向量(BM25)生成成功！词数: {len(sparse_emb)}")
except Exception as e:
    print(f"  [FAIL] Embedding 服务失败: {e}")

# 4. 测试 DeepSeek API
print("\n[完成] [4/7] 测试 DeepSeek API...")
try:
    from langchain_openai import ChatOpenAI
    api_key = os.getenv("DEEPSEEK_API_KEY")
    api_url = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1")
    model = os.getenv("MODEL", "deepseek-chat")
    
    chat = ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=api_url,
        temperature=0.3,
    )
    response = chat.invoke("你好，请回复'测试成功'")
    print(f"  [OK] DeepSeek API 调用成功！")
    print(f"  响应: {response.content[:50]}...")
except Exception as e:
    print(f"  [FAIL] DeepSeek API 调用失败: {e}")

# 5. 测试 RAG Pipeline
print("\n[5/7] 测试 RAG Pipeline...")
try:
    from rag_utils import retrieve_documents, _milvus_manager, _embedding_service

    # 确保集合已初始化
    _milvus_manager.init_collection(dense_dim=1024)

    # 测试检索（如果没有数据会返回空）
    result = retrieve_documents("测试查询", top_k=3)
    print(f"  [OK] RAG Pipeline 初始化成功！")
    print(f"  检索返回结果数: {len(result.get('docs', []))}")
    print(f"  检索模式: {result.get('meta', {}).get('retrieval_mode', 'unknown')}")
except Exception as e:
    print(f"  [FAIL] RAG Pipeline 测试失败: {e}")

# 6. 测试 API 路由
print("\n[完成] [6/7] 测试 FastAPI 服务状态...")
try:
    import requests
    response = requests.get("http://localhost:8001/docs", timeout=5)
    if response.status_code == 200:
        print(f"  [OK] FastAPI 服务正常！(状态码: {response.status_code})")
    else:
        print(f"  [WARN] FastAPI 返回异常状态码: {response.status_code}")
except Exception as e:
    print(f"  [FAIL] FastAPI 服务不可用: {e}")

# 7. 测试前端资源（如果有）
print("\n[完成] [7/7] 检查前端资源...")
frontend_dir = Path(__file__).resolve().parent / "frontend"
if frontend_dir.exists():
    index_file = frontend_dir / "index.html"
    if index_file.exists():
        print(f"  [OK] 前端资源目录存在: {frontend_dir}")
    else:
        print(f"  [WARN] 未找到 index.html")
else:
    print(f"  [INFO] 前端目录不存在: {frontend_dir}")

print("\n" + "=" * 60)
print("[OK] 架构连通性测试完成！")
print("=" * 60)
