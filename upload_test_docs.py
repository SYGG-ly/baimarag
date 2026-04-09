"""批量上传测试文档到 RAG 系统"""
import os
import sys
from pathlib import Path

# 添加 backend 到路径
_backend_dir = Path(__file__).resolve().parent / "backend"
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from dotenv import load_dotenv
load_dotenv()

import requests
import time

BASE_URL = "http://localhost:8001"
DOCS_DIR = Path(__file__).resolve().parent / "data" / "documents"

print("=" * 60)
print("批量上传测试文档")
print("=" * 60)

def upload_file(file_path: Path):
    """上传单个文件"""
    try:
        with open(file_path, "rb") as f:
            files = {"file": (file_path.name, f, "text/plain")}
            response = requests.post(f"{BASE_URL}/documents/upload", files=files, timeout=60)

        if response.status_code == 200:
            result = response.json()
            print(f"[OK] {file_path.name}")
            print(f"     - 处理分块: {result.get('chunks_processed', 0)}")
            print(f"     - 消息: {result.get('message', '')}")
            return True
        else:
            print(f"[FAIL] {file_path.name}")
            print(f"      错误: {response.text}")
            return False
    except Exception as e:
        print(f"[ERROR] {file_path.name}: {e}")
        return False

# 获取所有txt文件
txt_files = list(DOCS_DIR.glob("*.txt"))
print(f"\n找到 {len(txt_files)} 个文档待上传\n")

success_count = 0
for i, file_path in enumerate(txt_files, 1):
    print(f"[{i}/{len(txt_files)}] 上传: {file_path.name}")
    if upload_file(file_path):
        success_count += 1
    print()
    time.sleep(0.5)  # 稍微间隔一下避免请求过快

print("=" * 60)
print(f"上传完成！成功: {success_count}/{len(txt_files)}")
print("=" * 60)

# 查询文档列表
print("\n查询已上传文档列表:")
try:
    response = requests.get(f"{BASE_URL}/documents", timeout=10)
    if response.status_code == 200:
        result = response.json()
        docs = result.get("documents", [])
        print(f"共 {len(docs)} 个文档:")
        for doc in docs:
            print(f"  - {doc.get('filename')} ({doc.get('chunk_count')} 个分块)")
except Exception as e:
    print(f"查询失败: {e}")
