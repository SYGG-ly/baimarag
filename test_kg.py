"""测试脚本 - 验证 Neo4j 和 API 连接"""
import sys
sys.path.insert(0, 'backend')

from neo4j import GraphDatabase

def test_neo4j_direct():
    """直接测试 Neo4j"""
    print("=== 1. 直接测试 Neo4j ===")
    URI = 'bolt://localhost:7688'
    USER = 'neo4j'
    PASSWORD = 'password123'
    
    try:
        driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
        driver.verify_connectivity()
        print('OK - Neo4j 连接成功')
        
        with driver.session() as session:
            # 清空数据
            session.run("MATCH (n) DETACH DELETE n")
            print('OK - 已清空数据')
            
            # 创建测试数据
            session.run(
                "CREATE (e:Entity {name: $name, entity_type: $type, description: $desc})",
                name="LangChain", type="Framework", desc="LangChain框架教程"
            )
            print('OK - 已创建测试实体')
            
            # 查询
            result = session.run("MATCH (e:Entity) RETURN count(e) as count")
            count = result.single()["count"]
            print(f'OK - 当前实体数量: {count}')
            
            # 创建关系
            session.run("""
                MATCH (a:Entity {name: 'LangChain'}), (b:Entity {name: 'LangChain'})
                CREATE (a)-[r:RELATES_TO {type: 'related'}]->(b)
                RETURN r
            """)
            print('OK - 已创建测试关系')
        
        driver.close()
        return True
    except Exception as e:
        print(f'ERROR - {type(e).__name__}: {e}')
        return False

def test_neo4j_client():
    """测试 neo4j_client 模块"""
    print("\n=== 2. 测试 neo4j_client 模块 ===")
    try:
        from neo4j_client import get_neo4j_client
        
        client = get_neo4j_client()
        print(f'Client 类型: {type(client).__name__}')
        print(f'是否连接: {client.is_connected()}')
        
        # 获取统计
        stats = client.get_graph_stats()
        print(f'统计信息: {stats}')
        
        return True
    except Exception as e:
        print(f'ERROR - {type(e).__name__}: {e}')
        return False

def test_api():
    """测试后端 API"""
    print("\n=== 3. 测试后端 API ===")
    import requests
    
    try:
        # 测试图谱统计
        r = requests.get('http://localhost:8001/graph/stats', timeout=10)
        print(f'graph/stats - 状态码: {r.status_code}')
        if r.status_code == 200:
            print(f'响应: {r.json()}')
        else:
            print(f'错误响应: {r.text}')
        
        # 测试图谱可视化
        r = requests.get('http://localhost:8001/graph/visualization', timeout=10)
        print(f'\ngraph/visualization - 状态码: {r.status_code}')
        if r.status_code == 200:
            print(f'响应: {r.json()}')
        else:
            print(f'错误响应: {r.text}')
            
        return r.status_code == 200
    except Exception as e:
        print(f'ERROR - {type(e).__name__}: {e}')
        return False

if __name__ == "__main__":
    print("开始测试知识图谱功能...\n")
    
    result1 = test_neo4j_direct()
    result2 = test_neo4j_client()
    result3 = test_api()
    
    print("\n" + "="*50)
    print("测试结果汇总:")
    print(f"  Neo4j 直接连接: {'通过' if result1 else '失败'}")
    print(f"  neo4j_client: {'通过' if result2 else '失败'}")
    print(f"  后端 API: {'通过' if result3 else '失败'}")
    
    if all([result1, result2, result3]):
        print("\n所有测试通过!")
    else:
        print("\n存在问题，需要修复")
