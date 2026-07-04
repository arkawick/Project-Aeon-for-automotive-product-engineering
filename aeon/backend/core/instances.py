"""
Shared singleton instances for memory stores.
Import from here instead of instantiating inside each module — avoids
creating duplicate connections on every request.
"""
from memory.chroma_store import ChromaStore
from memory.neo4j_store import Neo4jStore

chroma = ChromaStore()
neo4j = Neo4jStore()
