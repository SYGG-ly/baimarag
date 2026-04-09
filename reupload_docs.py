"""重新上传所有文档以重建知识图谱"""
import os
import requests
from pathlib import Path

BACKEND_URL = "http://localhost:8001"
DOCS_DIR = Path(__file__).parent / "data" / "documents"

def reupload_documents():
    # 获取文档列表
    print("正在获取文档列表...")

    doc_files = list(DOCS_DIR.glob("*.txt")) + list(DOCS_DIR.glob("*.docx")) + list(DOCS_DIR.glob("*.pdf"))
    print(f"找到 {len(doc_files)} 个文档文件")

    for doc_file in doc_files:
        print(f"\n正在上传: {doc_file.name}")
        try:
            with open(doc_file, "rb") as f:
                files = {"file": (doc_file.name, f)}
                response = requests.post(f"{BACKEND_URL}/documents/upload", files=files, timeout=120)
                if response.status_code == 200:
                    result = response.json()
                    print(f"  成功: {result.get('message', 'OK')}")
                else:
                    print(f"  失败: {response.status_code} - {response.text}")
        except Exception as e:
            print(f"  上传出错: {e}")

    print("\n上传完成!")

if __name__ == "__main__":
    reupload_documents()
