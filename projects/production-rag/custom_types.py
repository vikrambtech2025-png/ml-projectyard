import pydantic

from typing import Optional

class RAGChunkSrc(pydantic.BaseModel):
    chunk: list[str]
    source_id: Optional[str] = None
    pages: list[str] = []

class RagUpsertResult(pydantic.BaseModel):
    inngested: int

class RAGSearchResult(pydantic.BaseModel):
    context: list[str]
    sources: list[str]
    pages: list[str] = []

class RAGQueryResult(pydantic.BaseModel):
    answer: str
    sources: list[str]
    pages: list[str] = []
    num_context: int