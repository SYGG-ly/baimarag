import re
import os
import sys
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse

# 确保可以导入 backend 目录下的模块
_backend_dir = Path(__file__).resolve().parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from schemas import (
    ChatRequest,
    ChatResponse,
    SessionListResponse,
    SessionInfo,
    SessionMessagesResponse,
    MessageInfo,
    SessionDeleteResponse,
    DocumentListResponse,
    DocumentInfo,
    DocumentUploadResponse,
    DocumentDeleteResponse,
    GraphNode,
    GraphEdge,
    GraphData,
    GraphQueryRequest,
    GraphQueryResponse,
    GraphStatsResponse,
    EntitySearchResponse,
)
from agent import chat_with_agent, chat_with_agent_stream, storage
from document_loader import DocumentLoader
from parent_chunk_store import ParentChunkStore
from milvus_writer import MilvusWriter
from milvus_client import MilvusManager
from embedding import EmbeddingService, EMBEDDING_DIM
from neo4j_client import Neo4jClient, get_neo4j_client
from entity_extractor import get_entity_extractor

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR.parent / "data"
UPLOAD_DIR = DATA_DIR / "documents"

loader = DocumentLoader()
parent_chunk_store = ParentChunkStore()
milvus_manager = MilvusManager()
embedding_service = EmbeddingService()
milvus_writer = MilvusWriter(embedding_service=embedding_service, milvus_manager=milvus_manager)

router = APIRouter()


@router.get("/sessions/{user_id}/{session_id}", response_model=SessionMessagesResponse)
async def get_session_messages(user_id: str, session_id: str):
    """获取指定会话的所有消息"""
    try:
        data = storage._load()
        if user_id not in data or session_id not in data[user_id]:
            return SessionMessagesResponse(messages=[])
        
        session_data = data[user_id][session_id]
        messages = []
        for msg_data in session_data.get("messages", []):
            messages.append(MessageInfo(
                type=msg_data["type"],
                content=msg_data["content"],
                timestamp=msg_data["timestamp"],
                rag_trace=msg_data.get("rag_trace")
            ))
        
        return SessionMessagesResponse(messages=messages)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{user_id}", response_model=SessionListResponse)
async def list_sessions(user_id: str):
    """获取用户的所有会话列表"""
    try:
        data = storage._load()
        if user_id not in data:
            return SessionListResponse(sessions=[])
        
        sessions = []
        for session_id, session_data in data[user_id].items():
            sessions.append(SessionInfo(
                session_id=session_id,
                updated_at=session_data.get("updated_at", ""),
                message_count=len(session_data.get("messages", []))
            ))
        
        # 按更新时间倒序排列
        sessions.sort(key=lambda x: x.updated_at, reverse=True)
        return SessionListResponse(sessions=sessions)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{user_id}/{session_id}", response_model=SessionDeleteResponse)
async def delete_session(user_id: str, session_id: str):
    """删除指定会话"""
    try:
        deleted = storage.delete_session(user_id, session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="会话不存在")
        return SessionDeleteResponse(session_id=session_id, message="成功删除会话")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    try:
        resp = chat_with_agent(request.message, request.user_id, request.session_id)
        if isinstance(resp, dict):
            return ChatResponse(**resp)
        return ChatResponse(response=resp)
    except Exception as e:
        message = str(e)
        match = re.search(r"Error code:\s*(\d{3})", message)
        if match:
            code = int(match.group(1))
            if code == 429:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "上游模型服务触发限流/额度限制（429）。请检查账号额度/模型状态。\n"
                        f"原始错误：{message}"
                    ),
                )
            if code in (401, 403):
                raise HTTPException(status_code=code, detail=message)
            raise HTTPException(status_code=code, detail=message)
        raise HTTPException(status_code=500, detail=message)


@router.post("/chat/stream")
async def chat_stream_endpoint(request: ChatRequest):
    """跟 Agent 对话 (流式)"""
    async def event_generator():
        try:
            # chat_with_agent_stream 已经生成了 SSE 格式的字符串 (data: {...}\n\n)
            async for chunk in chat_with_agent_stream(
                request.message, 
                request.user_id, 
                request.session_id
            ):
                yield chunk
        except Exception as e:
            error_data = {"type": "error", "content": str(e)}
            # SSE 格式错误
            yield f"data: {json.dumps(error_data)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents():
    """获取已上传的文档列表"""
    try:
        milvus_manager.init_collection(dense_dim=EMBEDDING_DIM)

        results = milvus_manager.query(
            output_fields=["filename", "file_type"],
            limit=10000,
        )
        
        # 按文件名分组统计
        file_stats = {}
        for item in results:
            filename = item.get("filename", "")
            file_type = item.get("file_type", "")
            if filename not in file_stats:
                file_stats[filename] = {
                    "filename": filename,
                    "file_type": file_type,
                    "chunk_count": 0
                }
            file_stats[filename]["chunk_count"] += 1
        
        documents = [DocumentInfo(**stats) for stats in file_stats.values()]
        return DocumentListResponse(documents=documents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文档列表失败: {str(e)}")


@router.post("/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """上传文档并进行embedding，同时提取实体存入Neo4j"""
    try:
        filename = file.filename
        file_lower = filename.lower()
        if not (file_lower.endswith(".pdf") or file_lower.endswith((".docx", ".doc")) or file_lower.endswith((".xlsx", ".xls")) or file_lower.endswith(".txt")):
            raise HTTPException(status_code=400, detail="仅支持 PDF、Word 和 Excel 文档")

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        milvus_manager.init_collection(dense_dim=EMBEDDING_DIM)

        delete_expr = f'filename == "{filename}"'
        try:
            milvus_manager.delete(delete_expr)
        except Exception:
            pass
        try:
            parent_chunk_store.delete_by_filename(filename)
        except Exception:
            pass

        file_path = UPLOAD_DIR / filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        try:
            new_docs = loader.load_document(str(file_path), filename)
        except Exception as doc_err:
            raise HTTPException(status_code=500, detail=f"文档处理失败: {doc_err}")

        if not new_docs:
            raise HTTPException(status_code=500, detail="文档处理失败，未能提取内容")

        parent_docs = [doc for doc in new_docs if int(doc.get("chunk_level", 0) or 0) in (1, 2)]
        leaf_docs = [doc for doc in new_docs if int(doc.get("chunk_level", 0) or 0) == 3]
        if not leaf_docs:
            raise HTTPException(status_code=500, detail="文档处理失败，未生成可检索叶子分块")

        parent_chunk_store.upsert_documents(parent_docs)
        milvus_writer.write_documents(leaf_docs)

        # Neo4j 知识图谱处理
        neo4j_client = get_neo4j_client()
        kg_entities_count = 0
        kg_relations_count = 0

        if neo4j_client.is_connected():
            try:
                import uuid
                doc_id = str(uuid.uuid4())

                # 1. 创建文档节点
                neo4j_client.create_document_node(doc_id, filename)

                # 2. 创建分块节点并关联
                for i, chunk in enumerate(leaf_docs):
                    chunk_id = chunk.get("chunk_id", f"chunk_{i}")
                    content = chunk.get("text", "")
                    neo4j_client.create_chunk_node(chunk_id, doc_id, content, i)
                    neo4j_client.link_document_chunk(doc_id, chunk_id)

                # 3. 提取实体和关系
                extractor = get_entity_extractor()
                chunks_for_extract = [{"chunk_id": c.get("chunk_id", ""), "text": c.get("text", "")} for c in leaf_docs]
                extraction_result = extractor.extract_from_documents(chunks_for_extract)

                # 4. 创建实体节点
                if extraction_result.get("entities"):
                    entities = extractor.deduplicate_entities(extraction_result["entities"])
                    neo4j_client.batch_create_entities(entities)
                    kg_entities_count = len(entities)

                # 5. 创建分块-实体关联
                for chunk_entity in extraction_result.get("chunk_entities", []):
                    chunk_id = chunk_entity.get("chunk_id", "")
                    for entity_name in chunk_entity.get("entities", []):
                        neo4j_client.link_chunk_entity(chunk_id, entity_name)

                # 6. 创建实体间关系
                if extraction_result.get("relations"):
                    relations = extractor.deduplicate_relations(extraction_result["relations"])
                    neo4j_client.batch_link_entities(relations)
                    kg_relations_count = len(relations)

                print(f"[Neo4j] Created {kg_entities_count} entities, {kg_relations_count} relations")
            except Exception as kg_err:
                print(f"[Neo4j] Warning: Failed to process knowledge graph: {kg_err}")

        return DocumentUploadResponse(
            filename=filename,
            chunks_processed=len(leaf_docs),
            message=(
                f"成功上传并处理 {filename}，叶子分块 {len(leaf_docs)} 个，"
                f"父级分块 {len(parent_docs)} 个（存入docstore）。"
                f"Neo4j知识图谱: {kg_entities_count}个实体, {kg_relations_count}个关系"
            ),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文档上传失败: {str(e)}")


@router.delete("/documents/{filename}", response_model=DocumentDeleteResponse)
async def delete_document(filename: str):
    """删除文档在 Milvus 中的向量（保留本地文件）"""
    try:
        milvus_manager.init_collection(dense_dim=EMBEDDING_DIM)

        delete_expr = f'filename == "{filename}"'
        result = milvus_manager.delete(delete_expr)
        parent_chunk_store.delete_by_filename(filename)

        # 同时删除 Neo4j 中的数据
        neo4j_client = get_neo4j_client()
        if neo4j_client.is_connected():
            try:
                neo4j_client.delete_document_and_related(filename)
            except Exception as kg_err:
                print(f"[Neo4j] Warning: Failed to delete document: {kg_err}")

        return DocumentDeleteResponse(
            filename=filename,
            chunks_deleted=result.get("delete_count", 0) if isinstance(result, dict) else 0,
            message=f"成功删除文档 {filename} 的向量数据（本地文件已保留）",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除文档失败: {str(e)}")


# ========== Neo4j 知识图谱 API ==========

@router.get("/graph/stats", response_model=GraphStatsResponse)
async def get_graph_stats():
    """获取知识图谱统计信息"""
    try:
        neo4j_client = get_neo4j_client()
        if not neo4j_client.is_connected():
            raise HTTPException(status_code=503, detail="Neo4j 服务未连接")

        stats = neo4j_client.get_graph_stats()
        return GraphStatsResponse(**stats)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取图谱统计失败: {str(e)}")


@router.get("/graph/entities/search", response_model=EntitySearchResponse)
async def search_entities(query: str = "", limit: int = 20):
    """搜索实体"""
    try:
        neo4j_client = get_neo4j_client()
        if not neo4j_client.is_connected():
            raise HTTPException(status_code=503, detail="Neo4j 服务未连接")

        entities = neo4j_client.search_entities(query, limit)
        return EntitySearchResponse(entities=entities, total=len(entities))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"搜索实体失败: {str(e)}")


@router.get("/graph/visualization", response_model=GraphData)
async def get_graph_visualization(limit: int = 500):
    """获取完整图谱可视化数据"""
    try:
        neo4j_client = get_neo4j_client()
        if not neo4j_client.is_connected():
            raise HTTPException(status_code=503, detail="Neo4j 服务未连接")

        graph_data = neo4j_client.get_full_graph(limit)
        return GraphData(
            nodes=[GraphNode(**n) for n in graph_data.get("nodes", [])],
            edges=[GraphEdge(**e) for e in graph_data.get("edges", [])]
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取图谱可视化数据失败: {str(e)}")


@router.post("/graph/query", response_model=GraphQueryResponse)
async def query_graph(request: GraphQueryRequest):
    """查询指定实体的关联图谱"""
    try:
        neo4j_client = get_neo4j_client()
        if not neo4j_client.is_connected():
            raise HTTPException(status_code=503, detail="Neo4j 服务未连接")

        result = neo4j_client.get_related_entities(request.query, request.depth or 2)

        center_node = None
        if result.get("center"):
            center_node = GraphNode(**result["center"])

        nodes = [GraphNode(**n) for n in result.get("nodes", [])]
        edges = [GraphEdge(**e) for e in result.get("edges", [])]

        return GraphQueryResponse(
            center=center_node,
            nodes=nodes,
            edges=edges,
            total_nodes=len(nodes),
            total_edges=len(edges)
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询图谱失败: {str(e)}")


@router.delete("/graph/clear")
async def clear_graph():
    """清空所有图谱数据（慎用）"""
    try:
        neo4j_client = get_neo4j_client()
        if not neo4j_client.is_connected():
            raise HTTPException(status_code=503, detail="Neo4j 服务未连接")

        neo4j_client.clear_all()
        return {"message": "图谱数据已清空"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"清空图谱失败: {str(e)}")
