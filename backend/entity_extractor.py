"""实体关系抽取服务 - 使用 LLM 从文本中提取实体和关系"""
import os
import re
import json
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional

_dotenv_path = Path(__file__).resolve().parent.parent / ".env"
from dotenv import load_dotenv
load_dotenv(_dotenv_path)

from langchain_openai import ChatOpenAI


class EntityExtractor:
    """实体和关系抽取器"""

    # 实体类型定义
    ENTITY_TYPES = [
        "TECHNOLOGY",      # 技术/框架/库
        "CONCEPT",         # 概念/理论
        "PRODUCT",         # 产品/工具
        "ORGANIZATION",    # 组织/公司
        "PERSON",          # 人物
        "METHOD",          # 方法/算法
        "DATABASE",        # 数据库/存储
        "API",             # API/接口
        "LANGUAGE",        # 编程语言
        "OTHER"            # 其他
    ]

    # 关系类型定义
    RELATION_TYPES = [
        "是", "属于", "包含", "实现", "用于",
        "依赖", "继承", "调用", "创建", "提供",
        "支持", "基于", "通过", "采用", "类似"
    ]

    def __init__(self):
        self.llm = self._init_llm()
        self.prompt_template = self._load_prompt_template()
        self.max_relations_per_entity = 5  # 每个实体最多关联的关系数

    def _init_llm(self) -> Optional[ChatOpenAI]:
        """初始化 LLM"""
        try:
            api_key = os.getenv("DEEPSEEK_API_KEY")
            api_url = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1")
            model = os.getenv("MODEL", "deepseek-chat")

            return ChatOpenAI(
                model=model,
                api_key=api_key,
                base_url=api_url,
                temperature=0.1,  # 低温度保证抽取稳定性
            )
        except Exception as e:
            print(f"Failed to initialize LLM: {e}")
            return None

    def _load_prompt_template(self) -> str:
        """加载提示词模板"""
        return """你是一个专业的知识图谱构建助手。请从以下文本中提取实体和关系。

文本内容：
{text}

请以 JSON 格式返回提取的实体和关系：

{{
    "entities": [
        {{
            "name": "实体名称",
            "type": "实体类型",
            "description": "实体的简要描述"
        }}
    ],
    "relations": [
        {{
            "source": "源实体名称",
            "target": "目标实体名称",
            "relation_type": "关系类型"
        }}
    ]
}}

注意事项：
1. 只提取有意义的实体，避免提取过于笼统的词
2. 实体名称要简洁准确
3. 关系类型要从以下列表中选择：{relation_types}
4. 实体类型要从以下列表中选择：{entity_types}
5. 如果没有找到实体或关系，返回空数组
6. JSON 格式必须严格正确，可以被 json.loads() 解析

请直接返回 JSON，不要包含任何其他文字："""

    def extract_from_text(self, text: str) -> Dict[str, Any]:
        """从文本中提取实体和关系"""
        if not self.llm:
            # 如果没有 LLM，使用简单的规则提取
            return self._rule_based_extract(text)

        # 截断过长的文本
        if len(text) > 2000:
            text = text[:2000] + "..."

        prompt = self.prompt_template.format(
            text=text,
            relation_types=", ".join(self.RELATION_TYPES),
            entity_types=", ".join(self.ENTITY_TYPES)
        )

        try:
            response = self.llm.invoke(prompt)
            content = response.content if hasattr(response, 'content') else str(response)

            # 尝试解析 JSON
            # 移除可能的 markdown 代码块标记
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]

            result = json.loads(content.strip())
            return {
                "entities": result.get("entities", []),
                "relations": result.get("relations", [])
            }
        except json.JSONDecodeError as e:
            print(f"JSON parse error: {e}")
            return {"entities": [], "relations": []}
        except Exception as e:
            print(f"LLM extraction error: {e}")
            return self._rule_based_extract(text)

    def _rule_based_extract(self, text: str) -> Dict[str, Any]:
        """基于规则的简单实体提取（备用方案）"""
        entities = []
        relations = []

        # 简单的正则匹配模式
        patterns = {
            "TECHNOLOGY": [
                r'\b(Python|JavaScript|TypeScript|Java|C\+\+|Go|Rust)\b',
                r'\b(FastAPI|LangChain|Vue|React|Angular)\b',
                r'\b(TensorFlow|PyTorch|Scikit-learn)\b',
                r'\b(Milvus|Neo4j|ChromaDB|PostgreSQL|MongoDB)\b',
            ],
            "CONCEPT": [
                r'\b(RAG|Embedding|Vector|Chunk|Retrieval)\b',
                r'\b(Agent|Tool|Chain|Prompt|Embedding)\b',
                r'\b(Transformer|LLM|GPT|RLHF)\b',
            ],
            "DATABASE": [
                r'\b(向量数据库|图数据库|关系型数据库|NoSQL)\b',
            ],
            "METHOD": [
                r'\b(混合检索|语义检索|相似度搜索|Rerank|Auto-Merging)\b',
                r'\b(分块|向量化|索引|查询扩展)\b',
            ]
        }

        seen_entities = set()

        for entity_type, type_patterns in patterns.items():
            for pattern in type_patterns:
                matches = re.findall(pattern, text, re.IGNORECASE)
                for match in matches:
                    if match not in seen_entities:
                        seen_entities.add(match)
                        entities.append({
                            "name": match,
                            "type": entity_type,
                            "description": f"从文本中识别的{entity_type.lower()}"
                        })

        return {"entities": entities, "relations": relations}

    def extract_from_documents(self, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """从多个文档分块中提取实体和关系"""
        all_entities = []
        all_relations = []
        chunk_entities = []
        
        # 采样策略：每 N 个 chunk 只抽取 1 个，减少重复关系
        sample_rate = 2  # 每 2 个 chunk 抽取 1 个
        max_relations_per_chunk = 10  # 每个 chunk 最多提取 10 个关系

        for idx, chunk in enumerate(chunks):
            chunk_id = chunk.get("chunk_id", "")
            text = chunk.get("text", "")

            if not text:
                continue

            # 采样：跳过部分 chunk
            if idx % sample_rate != 0:
                continue

            result = self.extract_from_text(text)

            # 限制每个 chunk 的关系数量
            chunk_relations = result.get("relations", [])[:max_relations_per_chunk]

            # 记录每个分块的实体
            chunk_entity_list = []
            for entity in result.get("entities", []):
                # 去重并添加到全局列表
                if entity["name"] not in [e["name"] for e in all_entities]:
                    all_entities.append(entity)
                chunk_entity_list.append(entity["name"])

            chunk_entities.append({
                "chunk_id": chunk_id,
                "entities": chunk_entity_list
            })

            # 添加关系（已限制数量）
            for relation in chunk_relations:
                # 确保关系两边实体都存在
                if relation["source"] in [e["name"] for e in all_entities] and \
                   relation["target"] in [e["name"] for e in all_entities]:
                    all_relations.append(relation)

        return {
            "entities": all_entities,
            "relations": all_relations,
            "chunk_entities": chunk_entities
        }

    def deduplicate_entities(self, entities: List[Dict]) -> List[Dict]:
        """对实体进行去重和合并"""
        seen = {}
        for entity in entities:
            name = entity.get("name", "").strip()
            if name and name not in seen:
                seen[name] = entity
            elif name in seen:
                # 合并描述
                existing_desc = seen[name].get("description", "")
                new_desc = entity.get("description", "")
                if new_desc and len(new_desc) > len(existing_desc):
                    seen[name]["description"] = new_desc
                # 优先保留更具体的类型
                if entity.get("type") != "OTHER":
                    seen[name]["type"] = entity.get("type")

        return list(seen.values())

    def deduplicate_relations(self, relations: List[Dict]) -> List[Dict]:
        """对关系进行去重，并限制每个实体的关系数量"""
        seen = set()
        unique = []
        entity_relation_count = {}  # 记录每个实体的关系数量
        
        for rel in relations:
            key = (rel.get("source", ""), rel.get("target", ""), rel.get("relation_type", ""))
            if key not in seen:
                seen.add(key)
                
                # 检查每个实体的关系数量限制
                source = rel.get("source", "")
                target = rel.get("target", "")
                src_count = entity_relation_count.get(source, 0)
                tgt_count = entity_relation_count.get(target, 0)
                
                # 如果两个实体都还有配额，添加这个关系
                if src_count < self.max_relations_per_entity and tgt_count < self.max_relations_per_entity:
                    unique.append(rel)
                    entity_relation_count[source] = src_count + 1
                    entity_relation_count[target] = tgt_count + 1

        return unique


# 全局单例
_entity_extractor = None


def get_entity_extractor() -> EntityExtractor:
    """获取实体抽取器单例"""
    global _entity_extractor
    if _entity_extractor is None:
        _entity_extractor = EntityExtractor()
    return _entity_extractor
