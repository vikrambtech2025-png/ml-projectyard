import numpy as np
from typing import List
from memory.models import Memory
from memory.embeddings import embed_text, cosine_similarity
from memory.database import get_session
from config import Config


class MemoryConsolidator:
    def __init__(self, session=None):
        self.session = session or get_session()
        self.similarity_threshold = 0.85
        self.prune_threshold = 0.15

    def close(self):
        self.session.close()

    def find_duplicates(self, user_id: int) -> List[List[Memory]]:
        memories = (
            self.session.query(Memory)
            .filter_by(user_id=user_id)
            .order_by(Memory.importance.desc())
            .all()
        )
        if len(memories) < 2:
            return []

        groups = []
        used = set()

        for i, m1 in enumerate(memories):
            if m1.id in used:
                continue
            group = [m1]
            used.add(m1.id)

            for j, m2 in enumerate(memories):
                if m2.id in used or m1.id == m2.id:
                    continue
                if m1.embedding and m2.embedding:
                    emb1 = np.frombuffer(m1.embedding, dtype=np.float32)
                    emb2 = np.frombuffer(m2.embedding, dtype=np.float32)
                    sim = cosine_similarity(emb1, emb2)
                    if sim > self.similarity_threshold:
                        group.append(m2)
                        used.add(m2.id)

            if len(group) > 1:
                groups.append(group)

        return groups

    def merge_group(self, group: List[Memory]) -> Memory:
        texts = [m.text for m in group]
        avg_imp = np.mean([m.importance for m in group])
        merged_text = " | ".join(dict.fromkeys(texts))

        combined_embedding = None
        if group[0].embedding:
            embs = [np.frombuffer(m.embedding, dtype=np.float32) for m in group if m.embedding]
            if embs:
                combined_embedding = np.mean(embs, axis=0)

        keep = group[0]
        keep.text = merged_text[:500]
        keep.importance = min(avg_imp * 1.2, 1.0)
        if combined_embedding is not None:
            keep.embedding = combined_embedding.tobytes()

        for mem in group[1:]:
            self.session.delete(mem)

        self.session.add(keep)
        return keep

    def consolidate(self, user_id: int) -> dict:
        groups = self.find_duplicates(user_id)
        merged_count = 0
        for group in groups:
            self.merge_group(group)
            merged_count += len(group) - 1

        pruned = self.session.query(Memory).filter(
            Memory.user_id == user_id,
            Memory.importance < self.prune_threshold,
        ).delete()

        self.session.commit()
        return {
            "groups_merged": len(groups),
            "duplicates_removed": merged_count,
            "low_importance_pruned": pruned,
        }

    def auto_consolidate(self, user_id: int, force: bool = False) -> dict:
        total = self.session.query(Memory).filter_by(user_id=user_id).count()
        if not force and total < 10:
            return {"skipped": True, "reason": f"Only {total} memories, need 10+"}
        return self.consolidate(user_id)
