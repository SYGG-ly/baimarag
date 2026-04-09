"""导入文档到知识图谱"""
import sys
sys.path.insert(0, 'backend')
import os
import requests

def upload_file(filepath):
    """上传文件到后端"""
    url = 'http://localhost:8001/documents/upload'
    
    with open(filepath, 'rb') as f:
        files = {'file': (os.path.basename(filepath), f, 'text/plain')}
        response = requests.post(url, files=files, timeout=120)
    
    print(f'Status: {response.status_code}')
    print(f'Response: {response.json()}')
    return response.status_code == 200

if __name__ == "__main__":
    filepath = r"C:\Users\27860\Desktop\LangChain框架教程.txt"
    
    if os.path.exists(filepath):
        print(f"Uploading: {filepath}")
        success = upload_file(filepath)
        if success:
            print("Upload successful!")
        else:
            print("Upload failed!")
    else:
        print(f"File not found: {filepath}")
