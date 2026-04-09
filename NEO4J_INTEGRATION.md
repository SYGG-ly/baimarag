# Neo4j 知识图谱集成说明

## 概述

本次更新为白马 RAG 系统添加了 Neo4j 知识图谱功能，实现了以下核心能力：

1. **文档上传时自动提取实体关系** - 使用 LLM 从文档中抽取实体和关系
2. **同时存储到向量库和图数据库** - Milvus + Neo4j 双存储
3. **混合检索** - 向量检索 + 知识图谱检索协同工作
4. **可视化知识图谱界面** - 前端新增图谱可视化模块

---

## 架构变更

```
原来的架构:
  文档 → 解析 → 分块 → 向量化 → Milvus

新增后:
  文档 → 解析 → 分块 → 向量化 → Milvus
                    ↓
              实体抽取 → Neo4j 图数据库
```

---

## 新增文件

| 文件 | 说明 |
|------|------|
| `backend/neo4j_client.py` | Neo4j 客户端封装 |
| `backend/entity_extractor.py` | LLM 实体关系抽取器 |
| `requirements_neo4j.txt` | Neo4j 依赖 |

## 修改文件

| 文件 | 修改内容 |
|------|----------|
| `docker-compose.yml` | 添加 Neo4j 服务配置 |
| `.env` | 添加 Neo4j 连接配置 |
| `backend/api.py` | 添加图谱 API 路由 |
| `backend/schemas.py` | 添加图谱相关 Schema |
| `backend/rag_pipeline.py` | 集成图谱检索节点 |
| `backend/rag_utils.py` | 添加图谱检索函数 |
| `frontend/index.html` | 添加知识图谱页面 |
| `frontend/script.js` | 添加图谱交互逻辑 |
| `frontend/style.css` | 添加图谱样式 |

---

## API 接口

### 图谱统计
```
GET /graph/stats
返回: { entities, documents, chunks, relations }
```

### 搜索实体
```
GET /graph/entities/search?query=关键词&limit=20
返回: { entities: [{name, type, description}], total }
```

### 获取可视化图谱
```
GET /graph/visualization?limit=500
返回: { nodes: [...], edges: [...] }
```

### 查询实体关联图
```
POST /graph/query
Body: { query: "实体名", depth: 2 }
返回: { center, nodes, edges, total_nodes, total_edges }
```

### 清空图谱
```
DELETE /graph/clear
```

---

## 数据模型

### 节点类型
- **Entity**: 实体节点 (name, type, description)
- **Document**: 文档节点 (doc_id, filename)
- **Chunk**: 分块节点 (chunk_id, content, position)

### 关系类型
- **OWNS**: User → Document
- **CONTAINS**: Document → Chunk
- **MENTIONS**: Chunk → Entity
- **RELATES_TO**: Entity → Entity
- **NEXT**: Chunk → Chunk

---

## 使用说明

### 1. 启动 Neo4j 服务
```bash
cd whiteHorse-RAG-master
docker-compose up -d neo4j_new
```

### 2. 访问 Neo4j Browser
```
http://localhost:7475
用户名: neo4j
密码: password123
```

### 3. 使用前端知识图谱
- 打开前端应用
- 点击侧边栏「知识图谱」按钮
- 查看统计信息、搜索实体、可视化图谱

### 4. 安装 Neo4j Python 库
```bash
pip install neo4j>=5.14.0
```

---

## 检索流程

用户提问时，系统会：

1. **向量检索** - 从 Milvus 检索相关文档片段
2. **图谱检索** - 从 Neo4j 检索相关实体和关系
3. **合并结果** - 将两种检索结果提供给 LLM 生成答案

---

## 前端功能

### 知识图谱页面
- 统计卡片：实体数、关系数、文档数
- 实体搜索：输入关键词搜索相关实体
- 图谱可视化：D3.js 力导向图展示
- 节点交互：点击节点查看详情和关联关系

### 实体类型颜色
| 类型 | 颜色 |
|------|------|
| TECHNOLOGY | #2D5016 (绿色) |
| CONCEPT | #C9A227 (黄色) |
| DATABASE | #3498DB (蓝色) |
| METHOD | #E74C3C (红色) |
| 其他 | #95A5A6 (灰色) |

---

## 注意事项

1. **首次使用需要上传文档** - 上传文档时会自动提取实体关系并存入 Neo4j
2. **Neo4j 默认关闭认证** - 生产环境建议启用认证
3. **社区版内存限制** - Neo4j 5.14 Community 最大支持 4GB 堆内存

---

## 下一步优化建议

1. 添加实体类型的自定义映射
2. 支持从 Neo4j Browser 直接查询
3. 添加图谱导出功能 (JSON/PNG)
4. 实现更复杂的图算法 (PageRank、社区检测)
5. 添加多跳推理能力
