import chromadb
from chromadb.config import Settings
from openai import OpenAI
import os


class FinancialSituationMemory:
    def __init__(self, name, config):
        self.config = config
        self.llm_provider = config.get("llm_provider", "deepseek").lower()  # 修改默认供应商
        
        # 根据LLM提供商配置embedding
        if "deepseek" in self.llm_provider or "deepseek-r1" in self.llm_provider:
            # DeepSeek使用配置文件中的配置
            from tradingagents.config.config_manager import ConfigManager
            try:
                config_manager = ConfigManager()
                models = config_manager.load_models()
                deepseek_config = next((m for m in models 
                    if m.provider == 'deepseek-r1' and m.enabled), None)
                
                if deepseek_config:
                    self.client = OpenAI(
                        base_url=deepseek_config.base_url,
                        api_key=deepseek_config.api_key or "EMPTY"
                    )
                else:
                    raise ValueError("未找到启用的DeepSeek配置")
            except Exception as e:
                print(f"Warning: 无法加载DeepSeek配置，禁用embedding功能: {e}")
                self.client = None
            
            # 使用DeepSeek支持的embedding模型，如果不支持则使用简单的文本匹配
            self.embedding = "text-embedding-ada-002"  # 或者使用DeepSeek支持的模型
            self.use_embedding = False  # 暂时禁用embedding功能
        elif "dashscope" in self.llm_provider or "alibaba" in self.llm_provider:
            # 阿里百炼不再使用DashScope，使用fallback机制
            self.use_embedding = False
            self.embedding = "text-embedding-v1"
        else:
            # OpenAI或其他兼容服务
            self.client = OpenAI(
                base_url=config.get("backend_url", "https://api.openai.com/v1"),
                api_key=config.get("api_key", os.getenv("OPENAI_API_KEY"))
            )
            self.embedding = "text-embedding-3-small"
            self.use_embedding = True

        # ChromaDB初始化保持不变
        self.chroma_client = chromadb.Client(Settings(allow_reset=True))
        
        # 创建或获取collection
        try:
            self.situation_collection = self.chroma_client.get_or_create_collection(name=name)
        except Exception as e:
            print(f"Warning: ChromaDB collection creation failed: {e}")
            self.situation_collection = None
        
    def get_embedding(self, text):
        """Get embedding using OpenAI compatible endpoint or fallback to simple hash"""
        if not self.use_embedding:
            # 使用简单的文本hash作为fallback
            import hashlib
            text_hash = hashlib.md5(text.encode()).hexdigest()
            # 转换为简单的数值向量
            return [float(int(text_hash[i:i+2], 16)) / 255.0 for i in range(0, min(32, len(text_hash)), 2)]
        
        try:
            # 使用OpenAI兼容的embedding
            response = self.client.embeddings.create(
                model=self.embedding,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"Warning: Embedding failed ({e}), using text similarity fallback")
            # Fallback to simple text hash
            import hashlib
            text_hash = hashlib.md5(text.encode()).hexdigest()
            return [float(int(text_hash[i:i+2], 16)) / 255.0 for i in range(0, min(32, len(text_hash)), 2)]

    def add_situations(self, situations_and_advice):
        """Add financial situations and their corresponding advice. Parameter is a list of tuples (situation, rec)"""
        
        # 如果collection未初始化，跳过添加
        if self.situation_collection is None:
            print("Warning: Memory collection not available, skipping situation addition")
            return
        
        try:
            situations = []
            advice = []
            ids = []
            embeddings = []

            offset = self.situation_collection.count()

            for i, (situation, recommendation) in enumerate(situations_and_advice):
                situations.append(situation)
                advice.append(recommendation)
                ids.append(str(offset + i))
                embeddings.append(self.get_embedding(situation))

            self.situation_collection.add(
                documents=situations,
                metadatas=[{"recommendation": rec} for rec in advice],
                embeddings=embeddings,
                ids=ids,
            )
        except Exception as e:
            print(f"Warning: Failed to add situations to memory ({e})")

    def get_memories(self, current_situation, n_matches=1):
        """Find matching recommendations using embeddings or return empty if disabled"""
        # 如果collection未初始化或embedding被禁用，返回空结果
        if self.situation_collection is None:
            print("Warning: Memory collection not available, returning empty memories")
            return []
        
        try:
            query_embedding = self.get_embedding(current_situation)

            results = self.situation_collection.query(
                query_embeddings=[query_embedding],
                n_results=n_matches,
                include=["metadatas", "documents", "distances"],
            )

            matched_results = []
            if results["documents"] and len(results["documents"][0]) > 0:
                for i in range(len(results["documents"][0])):
                    matched_results.append(
                        {
                            "matched_situation": results["documents"][0][i],
                            "recommendation": results["metadatas"][0][i]["recommendation"],
                            "similarity_score": 1 - results["distances"][0][i],
                        }
                    )

            return matched_results
        except Exception as e:
            print(f"Warning: Memory retrieval failed ({e}), returning empty memories")
            return []


if __name__ == "__main__":
    # Example usage
    matcher = FinancialSituationMemory()

    # Example data
    example_data = [
        (
            "High inflation rate with rising interest rates and declining consumer spending",
            "Consider defensive sectors like consumer staples and utilities. Review fixed-income portfolio duration.",
        ),
        (
            "Tech sector showing high volatility with increasing institutional selling pressure",
            "Reduce exposure to high-growth tech stocks. Look for value opportunities in established tech companies with strong cash flows.",
        ),
        (
            "Strong dollar affecting emerging markets with increasing forex volatility",
            "Hedge currency exposure in international positions. Consider reducing allocation to emerging market debt.",
        ),
        (
            "Market showing signs of sector rotation with rising yields",
            "Rebalance portfolio to maintain target allocations. Consider increasing exposure to sectors benefiting from higher rates.",
        ),
    ]

    # Add the example situations and recommendations
    matcher.add_situations(example_data)

    # Example query
    current_situation = """
    Market showing increased volatility in tech sector, with institutional investors 
    reducing positions and rising interest rates affecting growth stock valuations
    """

    try:
        recommendations = matcher.get_memories(current_situation, n_matches=2)

        for i, rec in enumerate(recommendations, 1):
            print(f"\nMatch {i}:")
            print(f"Similarity Score: {rec['similarity_score']:.2f}")
            print(f"Matched Situation: {rec['matched_situation']}")
            print(f"Recommendation: {rec['recommendation']}")

    except Exception as e:
        print(f"Error during recommendation: {str(e)}")
