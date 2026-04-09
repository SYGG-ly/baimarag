"""测试 Neo4j 连接"""
import sys
sys.path.insert(0, r'f:\rag项目4\whiteHorse-RAG-master\whiteHorse-RAG-master')

from neo4j import GraphDatabase

URI = "bolt://localhost:7688"
USER = "neo4j"
PASSWORD = "password123"

def test_connection():
    try:
        driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))
        driver.verify_connectivity()
        print("连接成功!")
        
        with driver.session() as session:
            result = session.run("MATCH (e:Entity) RETURN count(e) as count")
            count = result.single()["count"]
            print(f"实体数量: {count}")
            
            result = session.run("MATCH ()-[r:RELATES_TO]->() RETURN count(r) as count")
            count = result.single()["count"]
            print(f"关系数量: {count}")
        
        driver.close()
    except Exception as e:
        print(f"连接失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_connection()
