"""测试 Neo4j 连接"""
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

if __name__ == "__main__":
    test_connection()
