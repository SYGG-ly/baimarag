"""Neo4j 知识图谱客户端 - 用于存储和查询实体关系"""
import os
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

# 强制重新加载环境变量
_dotenv_path = Path(__file__).resolve().parent.parent / ".env"
from dotenv import load_dotenv
load_dotenv(_dotenv_path, override=True)

# 立即加载环境变量到 os.environ
from dotenv import dotenv_values
_env_values = dotenv_values(_dotenv_path)
for key, value in _env_values.items():
    if value is not None:
        os.environ[key] = value


class Neo4jClient:
    """Neo4j 图数据库客户端"""

    def __init__(self):
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7688")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "password123")
        self._driver = None

    def connect(self):
        """建立连接"""
        if self._driver is None:
            try:
                from neo4j import GraphDatabase
                self._driver = GraphDatabase.driver(
                    self.uri,
                    auth=(self.user, self.password)
                )
                # 验证连接
                self._driver.verify_connectivity()
                print(f"Connected to Neo4j at {self.uri}")
            except Exception as e:
                print(f"Failed to connect to Neo4j: {e}")
                self._driver = None
        return self._driver is not None

    def close(self):
        """关闭连接"""
        if self._driver:
            self._driver.close()
            self._driver = None
            print("Neo4j connection closed")

    def is_connected(self) -> bool:
        """检查连接状态"""
        if self._driver is None:
            return self.connect()
        try:
            self._driver.verify_connectivity()
            return True
        except:
            return False

    # ========== 节点操作 ==========

    def create_entity_node(self, name: str, entity_type: str,
                          description: str = None, doc_id: str = None) -> Optional[str]:
        """创建实体节点"""
        if not self.is_connected():
            return None

        with self._driver.session() as session:
            result = session.run("""
                MERGE (e:Entity {name: $name})
                SET e.type = $entity_type,
                    e.description = COALESCE($description, e.description),
                    e.doc_id = COALESCE($doc_id, e.doc_id),
                    e.updated_at = datetime()
                RETURN elementId(e) as entity_id
            """, name=name, entity_type=entity_type,
                description=description, doc_id=doc_id)
            record = result.single()
            return record["entity_id"] if record else None

    def create_document_node(self, doc_id: str, filename: str,
                             user_id: str = "default") -> bool:
        """创建文档节点"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("""
                MERGE (d:Document {doc_id: $doc_id})
                SET d.filename = $filename,
                    d.user_id = $user_id,
                    d.created_at = datetime()
            """, doc_id=doc_id, filename=filename, user_id=user_id)
            return True

    def create_chunk_node(self, chunk_id: str, doc_id: str,
                         content: str, position: int = 0) -> bool:
        """创建分块节点"""
        if not self.is_connected():
            return False

        # 限制内容长度
        content_short = content[:1000] if len(content) > 1000 else content

        with self._driver.session() as session:
            session.run("""
                MERGE (c:Chunk {chunk_id: $chunk_id})
                SET c.doc_id = $doc_id,
                    c.content = $content,
                    c.position = $position,
                    c.created_at = datetime()
            """, chunk_id=chunk_id, doc_id=doc_id,
                content=content_short, position=position)
            return True

    # ========== 关系操作 ==========

    def link_document_chunk(self, doc_id: str, chunk_id: str) -> bool:
        """关联文档和分块"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("""
                MATCH (d:Document {doc_id: $doc_id})
                MATCH (c:Chunk {chunk_id: $chunk_id})
                MERGE (d)-[:CONTAINS]->(c)
            """, doc_id=doc_id, chunk_id=chunk_id)
            return True

    def link_chunk_entity(self, chunk_id: str, entity_name: str) -> bool:
        """关联分块和实体"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("""
                MATCH (c:Chunk {chunk_id: $chunk_id})
                MATCH (e:Entity {name: $entity_name})
                MERGE (c)-[:MENTIONS]->(e)
            """, chunk_id=chunk_id, entity_name=entity_name)
            return True

    def link_chunks_sequence(self, chunk_id1: str, chunk_id2: str) -> bool:
        """关联分块顺序"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("""
                MATCH (c1:Chunk {chunk_id: $chunk_id1})
                MATCH (c2:Chunk {chunk_id: $chunk_id2})
                MERGE (c1)-[:NEXT]->(c2)
            """, chunk_id1=chunk_id1, chunk_id2=chunk_id2)
            return True

    def create_entity_relation(self, source_name: str, target_name: str,
                              relation_type: str) -> bool:
        """创建实体间关系"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("""
                MATCH (s:Entity {name: $source_name})
                MATCH (t:Entity {name: $target_name})
                MERGE (s)-[r:RELATES_TO {relation_type: $relation_type}]->(t)
                SET r.updated_at = datetime()
            """, source_name=source_name, target_name=target_name,
                relation_type=relation_type)
            return True

    # ========== 批量操作 ==========

    def batch_create_entities(self, entities: List[Dict[str, Any]]) -> int:
        """批量创建实体"""
        if not self.is_connected() or not entities:
            return 0

        count = 0
        with self._driver.session() as session:
            for entity in entities:
                session.run("""
                    MERGE (e:Entity {name: $name})
                    SET e.type = $entity_type,
                        e.description = COALESCE($description, e.description),
                        e.updated_at = datetime()
                """, name=entity.get("name", ""),
                    entity_type=entity.get("type", "UNKNOWN"),
                    description=entity.get("description"))
                count += 1
        return count

    def batch_link_entities(self, relations: List[Dict[str, str]]) -> int:
        """批量创建实体关系"""
        if not self.is_connected() or not relations:
            return 0

        count = 0
        with self._driver.session() as session:
            for rel in relations:
                session.run("""
                    MATCH (s:Entity {name: $source})
                    MATCH (t:Entity {name: $target})
                    MERGE (s)-[r:RELATES_TO {relation_type: $rel_type}]->(t)
                """, source=rel.get("source", ""),
                    target=rel.get("target", ""),
                    rel_type=rel.get("relation_type", "RELATED"))
                count += 1
        return count

    def batch_link_chunk_entity(self, links: List[Dict[str, str]]) -> int:
        """批量关联分块和实体"""
        if not self.is_connected() or not links:
            return 0

        count = 0
        with self._driver.session() as session:
            for link in links:
                session.run("""
                    MATCH (c:Chunk {chunk_id: $chunk_id})
                    MATCH (e:Entity {name: $entity_name})
                    MERGE (c)-[:MENTIONS]->(e)
                """, chunk_id=link.get("chunk_id", ""),
                    entity_name=link.get("entity_name", ""))
                count += 1
        return count

    # ========== 查询操作 ==========

    def search_entities(self, query: str, limit: int = 20) -> List[Dict]:
        """搜索实体"""
        if not self.is_connected():
            return []

        with self._driver.session() as session:
            result = session.run("""
                MATCH (e:Entity)
                WHERE toLower(e.name) CONTAINS toLower($search_term)
                RETURN e.name as name, e.type as type,
                       e.description as description
                LIMIT $limit
            """, search_term=query, limit=limit)

            return [dict(record) for record in result]

    def get_related_entities(self, entity_name: str, depth: int = 2) -> Dict[str, Any]:
        """获取实体的关联实体"""
        if not self.is_connected():
            return {"nodes": [], "edges": [], "center": None}

        with self._driver.session() as session:
            # 查询中心实体
            center_result = session.run("""
                MATCH (e:Entity {name: $name})
                RETURN e.name as name, e.type as type, e.description as description
            """, name=entity_name)

            center = None
            for record in center_result:
                center = {
                    "id": f"entity_{record['name']}",
                    "label": record['name'],
                    "type": record['type'] or 'Unknown',
                    "description": record.get('description') or '',
                    "nodeType": "center"
                }
                break

            if not center:
                return {"nodes": [], "edges": [], "center": None}

            # 查询关联实体
            related_result = session.run("""
                MATCH path = (center:Entity {name: $name})-[:RELATES_TO*1..%d]-(related:Entity)
                WHERE center.name = $name AND related.name <> center.name
                RETURN center, related, path
                LIMIT 100
            """ % depth, name=entity_name)

            nodes = {center["id"]: center}
            edges = []
            seen_edges = set()

            for record in related_result:
                related = record["related"]
                rel_node = {
                    "id": f"entity_{related['name']}",
                    "label": related['name'],
                    "type": related.get('type', 'UNKNOWN') or 'Unknown',
                    "description": related.get('description') or '',
                    "nodeType": "entity"
                }
                nodes[rel_node["id"]] = rel_node

                # 提取关系信息
                path = record["path"]
                if path:
                    rels = list(path.relationships)
                    if rels:
                        rel = rels[-1]  # 取最后一个关系
                        rel_label = rel.get('relation_type') or 'RELATED'
                        edge_id = f"edge_{center['label']}_{related['name']}_{rel_label}"
                        if edge_id not in seen_edges:
                            seen_edges.add(edge_id)
                            edges.append({
                                "id": edge_id,
                                "source": center["id"],
                                "target": rel_node["id"],
                                "label": rel_label,
                                "type": "RELATES_TO"
                            })

            return {
                "nodes": list(nodes.values()),
                "edges": edges,
                "center": center
            }

    def get_entities_for_chunk(self, chunk_id: str) -> List[Dict]:
        """获取分块关联的实体"""
        if not self.is_connected():
            return []

        with self._driver.session() as session:
            result = session.run("""
                MATCH (c:Chunk {chunk_id: $chunk_id})-[:MENTIONS]->(e:Entity)
                RETURN e.name as name, e.type as type, e.description as description
            """, chunk_id=chunk_id)

            return [dict(record) for record in result]

    def get_full_graph(self, limit: int = 500) -> Dict[str, Any]:
        """获取完整图谱用于可视化"""
        if not self.is_connected():
            return {"nodes": [], "edges": []}

        with self._driver.session() as session:
            # 获取所有实体节点
            nodes_result = session.run("""
                MATCH (e:Entity)
                RETURN e.name as name, e.type as type, e.description as description
                LIMIT $limit
            """, limit=limit)

            nodes = []
            node_ids = set()
            for record in nodes_result:
                node_id = f"entity_{record['name']}"
                if node_id not in node_ids:
                    node_ids.add(node_id)
                    nodes.append({
                        "id": node_id,
                        "label": record['name'],
                        "type": record['type'] or 'Unknown',
                        "description": record.get('description') or '',
                        "nodeType": "entity"
                    })

            # 获取所有关系
            edges_result = session.run("""
                MATCH (s:Entity)-[r:RELATES_TO]->(t:Entity)
                RETURN s.name as source, t.name as target,
                       r.relation_type as rel_type
                LIMIT $limit
            """, limit=limit)

            edges = []
            seen = set()
            for record in edges_result:
                edge_id = f"edge_{record['source']}_{record['target']}"
                if edge_id not in seen:
                    seen.add(edge_id)
                    edges.append({
                        "id": edge_id,
                        "source": f"entity_{record['source']}",
                        "target": f"entity_{record['target']}",
                        "label": record.get('rel_type') or 'RELATED',
                        "type": "RELATES_TO"
                    })

            return {"nodes": nodes, "edges": edges}

    def get_graph_stats(self) -> Dict[str, int]:
        """获取图谱统计信息"""
        if not self.is_connected():
            return {"entities": 0, "documents": 0, "chunks": 0, "relations": 0}

        with self._driver.session() as session:
            stats = {}

            # 统计实体
            result = session.run("MATCH (e:Entity) RETURN count(e) as count")
            stats["entities"] = result.single()["count"] if result.peek() else 0

            # 统计文档
            result = session.run("MATCH (d:Document) RETURN count(d) as count")
            stats["documents"] = result.single()["count"] if result.peek() else 0

            # 统计分块
            result = session.run("MATCH (c:Chunk) RETURN count(c) as count")
            stats["chunks"] = result.single()["count"] if result.peek() else 0

            # 统计关系
            result = session.run("MATCH ()-[r:RELATES_TO]->() RETURN count(r) as count")
            stats["relations"] = result.single()["count"] if result.peek() else 0

            return stats

    # ========== 删除操作 ==========

    def delete_document_and_related(self, doc_id: str) -> bool:
        """删除文档及关联的分块和实体关系"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            # 删除分块节点及其关联
            session.run("""
                MATCH (d:Document {doc_id: $doc_id})
                OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
                OPTIONAL MATCH (c)-[r1]-()
                DELETE r1
                DELETE c
                DELETE d
            """, doc_id=doc_id)

            return True

    def clear_all(self) -> bool:
        """清空所有数据（慎用）"""
        if not self.is_connected():
            return False

        with self._driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("All Neo4j data cleared")
            return True


# 全局单例
_neo4j_client = None


def get_neo4j_client() -> Neo4jClient:
    """获取 Neo4j 客户端单例"""
    global _neo4j_client
    if _neo4j_client is None:
        _neo4j_client = Neo4jClient()
        _neo4j_client.connect()
    return _neo4j_client
