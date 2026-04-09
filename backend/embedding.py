"""文本向量化服务 - 支持密集向量和稀疏向量（BM25）"""
import os
import re
import sys
import math
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv

_backend_dir = Path(__file__).resolve().parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

load_dotenv()

# Silicon Flow API 配置
SILICON_FLOW_API_KEY = os.getenv("SILICON_FLOW_API_KEY", "")
SILICON_FLOW_BASE_URL = os.getenv("SILICON_FLOW_BASE_URL", "https://api.siliconflow.cn/v1")

# 嵌入模型配置
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local")  # local 或 openai
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "BAAI/bge-large-zh-v1.5")
EMBEDDING_DIM = 1024  # BAAI/bge-large-zh-v1.5 输出 1024 维


class OpenAIEmbeddingModel:
    """OpenAI/Silicon Flow 嵌入模型封装"""

    _instance = None
    _client = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def load_model(self):
        """延迟加载模型"""
        if self._client is None:
            print(f"正在初始化 OpenAI Embedding: {EMBEDDING_MODEL}...")
            from langchain_openai import OpenAIEmbeddings

            self._client = OpenAIEmbeddings(
                model=EMBEDDING_MODEL,
                api_key=SILICON_FLOW_API_KEY,
                base_url=SILICON_FLOW_BASE_URL,
            )
            print("OpenAI Embedding 初始化完成！")
        return self._client

    def encode(self, texts, normalize=True):
        """生成文本嵌入向量"""
        client = self.load_model()
        embeddings = client.embed_documents(texts)
        if normalize:
            # L2 归一化
            import numpy as np
            embeddings = [np.array(e) / np.linalg.norm(e) for e in embeddings]
        return embeddings


class LocalEmbeddingModel:
    """本地嵌入模型封装"""

    _instance = None
    _model = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def load_model(self):
        """延迟加载模型，避免启动时卡顿"""
        if self._model is None:
            # 设置 HuggingFace 国内镜像
            os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
            print(f"正在加载本地嵌入模型: {EMBEDDING_MODEL}...")
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(EMBEDDING_MODEL)
            print("模型加载完成！")
        return self._model

    def encode(self, texts, normalize=True):
        """生成文本嵌入向量"""
        model = self.load_model()
        embeddings = model.encode(texts, normalize_embeddings=normalize)
        return embeddings.tolist()


# 根据配置选择嵌入模型
# silicon_flow 和 openai 都使用 OpenAIEmbeddingModel
_embedding_model = OpenAIEmbeddingModel() if EMBEDDING_PROVIDER in ("openai", "silicon_flow") else LocalEmbeddingModel()


class EmbeddingService:
    """文本向量化服务 - 支持密集向量和稀疏向量"""

    def __init__(self):
        # BM25 参数
        self.k1 = 1.5  # 词频饱和参数
        self.b = 0.75  # 文档长度归一化参数
        
        # 词汇表（用于将词映射到稀疏向量索引）
        self._vocab = {}
        self._vocab_counter = 0
        
        # 文档频率统计（用于 IDF 计算）
        self._doc_freq = Counter()
        self._total_docs = 0
        self._avg_doc_len = 0

    def get_embeddings(self, texts: list[str]) -> list[list[float]]:
        """
        调用本地嵌入模型生成密集向量
        :param texts: 待转换的文本列表（支持批量）
        :return: 向量列表
        """
        try:
            embeddings = _embedding_model.encode(texts)
            return embeddings
        except Exception as e:
            raise Exception(f"嵌入模型调用失败: {str(e)}")

    def tokenize(self, text: str) -> list[str]:
        """
        简单分词器 - 支持中英文混合
        :param text: 输入文本
        :return: 分词结果
        """
        # 中文按字符分割，英文按空格和标点分割
        # 移除标点和特殊字符
        text = text.lower()
        
        tokens = []
        # 匹配中文字符
        chinese_pattern = re.compile(r'[\u4e00-\u9fff]')
        # 匹配英文单词
        english_pattern = re.compile(r'[a-zA-Z]+')
        
        i = 0
        while i < len(text):
            char = text[i]
            if chinese_pattern.match(char):
                # 中文字符单独作为一个 token
                tokens.append(char)
                i += 1
            elif english_pattern.match(char):
                # 英文单词
                match = english_pattern.match(text[i:])
                if match:
                    tokens.append(match.group())
                    i += len(match.group())
            else:
                i += 1
        
        return tokens

    def fit_corpus(self, texts: list[str]):
        """
        拟合语料库，计算 IDF 和平均文档长度
        :param texts: 文档列表
        """
        self._total_docs = len(texts)
        total_len = 0
        
        for text in texts:
            tokens = self.tokenize(text)
            total_len += len(tokens)
            
            # 统计文档频率（每个词在多少文档中出现）
            unique_tokens = set(tokens)
            for token in unique_tokens:
                self._doc_freq[token] += 1
                
                # 建立词汇表
                if token not in self._vocab:
                    self._vocab[token] = self._vocab_counter
                    self._vocab_counter += 1
        
        self._avg_doc_len = total_len / self._total_docs if self._total_docs > 0 else 1

    def get_sparse_embedding(self, text: str) -> dict:
        """
        生成 BM25 稀疏向量
        :param text: 输入文本
        :return: 稀疏向量 {index: value, ...}
        """
        tokens = self.tokenize(text)
        doc_len = len(tokens)
        tf = Counter(tokens)
        
        sparse_vector = {}
        
        for token, freq in tf.items():
            if token not in self._vocab:
                # 新词加入词汇表
                self._vocab[token] = self._vocab_counter
                self._vocab_counter += 1
            
            idx = self._vocab[token]
            
            # 计算 IDF
            df = self._doc_freq.get(token, 0)
            if df == 0:
                # 新词，使用平滑 IDF
                idf = math.log((self._total_docs + 1) / 1)
            else:
                idf = math.log((self._total_docs - df + 0.5) / (df + 0.5) + 1)
            
            # 计算 BM25 分数
            numerator = freq * (self.k1 + 1)
            denominator = freq + self.k1 * (1 - self.b + self.b * doc_len / max(self._avg_doc_len, 1))
            score = idf * numerator / denominator
            
            if score > 0:
                sparse_vector[idx] = float(score)
        
        return sparse_vector

    def get_sparse_embeddings(self, texts: list[str]) -> list[dict]:
        """
        批量生成 BM25 稀疏向量
        :param texts: 文本列表
        :return: 稀疏向量列表
        """
        return [self.get_sparse_embedding(text) for text in texts]

    def get_all_embeddings(self, texts: list[str]) -> tuple[list[list[float]], list[dict]]:
        """
        同时生成密集向量和稀疏向量
        :param texts: 文本列表
        :return: (密集向量列表, 稀疏向量列表)
        """
        dense_embeddings = self.get_embeddings(texts)
        sparse_embeddings = self.get_sparse_embeddings(texts)
        return dense_embeddings, sparse_embeddings