"""
Hybrid retriever for the Marine Advisory Knowledge Base.

Two independent rankers are fused with Reciprocal Rank Fusion (RRF):
  1. Okapi BM25 over word tokens (lexical precision).
  2. Cosine similarity over L2-normalised TF-IDF vectors of word + character
     trigram features (a dense in-memory vector index, robust to spelling
     variants such as "harbour" / "harbor" or "kattumaram" / "kattumaran").

No external service is needed, so retrieval works offline and is deterministic,
which keeps the benchmark reproducible.
"""
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional

import numpy as np

from app.rag.corpus import KB_DOCUMENTS

_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be", "by", "at", "as", "it",
    "its", "with", "from", "that", "this", "these", "those", "can", "which", "what", "when", "where", "why",
    "how", "do", "does", "i", "my", "me", "we", "our", "you", "your", "about", "into", "than", "there", "their",
    "has", "have", "was", "were", "will", "would", "should", "could", "may", "not", "no", "so", "if", "also",
}

_SYNONYMS = {
    "harbour": "harbor", "kattumaran": "kattumaram", "catamaran": "kattumaram", "trawlers": "trawler",
    "boats": "boat", "fishermen": "fisherman", "fishers": "fisherman", "cyclones": "cyclone",
    "storms": "storm", "waves": "wave", "tides": "tide", "fronts": "front", "eddies": "eddy",
    "sanctuary": "sanctuary", "mpas": "mpa", "turtles": "turtle", "prawns": "prawn", "shrimp": "prawn",
    "sardines": "sardine", "mathi": "sardine", "ayala": "mackerel", "bangda": "mackerel",
    "surmai": "seer", "vanjaram": "seer", "paplet": "pomfret", "border": "imbl", "boundary": "imbl",
    "warming": "heatwave", "temperature": "sst", "chl": "chlorophyll",
}


def _tokens(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9ऀ-෿]+", text.lower())
    out = []
    for w in words:
        w = _SYNONYMS.get(w, w)
        if w in _STOP or len(w) < 2:
            continue
        out.append(w)
    return out


def _char_ngrams(text: str, n: int = 3) -> List[str]:
    grams: List[str] = []
    for w in _tokens(text):
        padded = f"#{w}#"
        grams.extend(padded[i:i + n] for i in range(max(1, len(padded) - n + 1)))
    return grams


class HybridKnowledgeRetriever:
    def __init__(self, documents: List[Dict[str, str]]) -> None:
        self.docs = documents
        self._doc_text = [f"{d['title']}. {d['title']}. {d['text']}" for d in documents]
        self._doc_tokens = [_tokens(t) for t in self._doc_text]

        # ---- BM25 statistics ----
        self.k1, self.b = 1.5, 0.75
        self._avgdl = sum(len(t) for t in self._doc_tokens) / max(1, len(self._doc_tokens))
        df: Counter = Counter()
        for toks in self._doc_tokens:
            df.update(set(toks))
        n = len(self._doc_tokens)
        self._idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}
        self._tf = [Counter(t) for t in self._doc_tokens]

        # ---- TF-IDF vector index (word + char trigram features) ----
        feats = [self._features(t) for t in self._doc_text]
        vocab: Dict[str, int] = {}
        for f in feats:
            for k in f:
                vocab.setdefault(k, len(vocab))
        self._vocab = vocab
        vdf = np.zeros(len(vocab))
        for f in feats:
            for k in f:
                vdf[vocab[k]] += 1
        self._vidf = np.log((1 + n) / (1 + vdf)) + 1.0
        self._matrix = np.vstack([self._vectorize(f) for f in feats])

    @staticmethod
    def _features(text: str) -> Counter:
        c: Counter = Counter(f"w:{t}" for t in _tokens(text))
        c.update(f"c:{g}" for g in _char_ngrams(text))
        return c

    def _vectorize(self, feats: Counter) -> np.ndarray:
        vec = np.zeros(len(self._vocab))
        for k, v in feats.items():
            idx = self._vocab.get(k)
            if idx is not None:
                vec[idx] = (1 + math.log(v)) * self._vidf[idx]
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def _bm25_scores(self, q_tokens: List[str]) -> np.ndarray:
        scores = np.zeros(len(self.docs))
        for i, tf in enumerate(self._tf):
            dl = len(self._doc_tokens[i])
            s = 0.0
            for q in q_tokens:
                f = tf.get(q, 0)
                if not f:
                    continue
                s += self._idf.get(q, 0.0) * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
            scores[i] = s
        return scores

    def search(self, query: str, k: int = 4, category: Optional[str] = None) -> List[Dict[str, Any]]:
        q_tokens = _tokens(query)
        if not q_tokens:
            return []
        bm25 = self._bm25_scores(q_tokens)
        cos = self._matrix @ self._vectorize(self._features(query))

        rrf = np.zeros(len(self.docs))
        for ranking in (np.argsort(-bm25), np.argsort(-cos)):
            for rank, idx in enumerate(ranking):
                rrf[idx] += 1.0 / (60 + rank + 1)

        order = np.argsort(-rrf)
        results: List[Dict[str, Any]] = []
        for idx in order:
            if bm25[idx] <= 0 and cos[idx] < 0.12:
                continue
            d = self.docs[idx]
            if category and d["category"].lower() != category.lower():
                continue
            results.append({
                "id": d["id"],
                "title": d["title"],
                "category": d["category"],
                "source": d["source"],
                "text": d["text"],
                "score": round(float(rrf[idx]) * 1000, 2),
                "bm25": round(float(bm25[idx]), 3),
                "cosine": round(float(cos[idx]), 3),
            })
            if len(results) >= k:
                break
        return results

    def categories(self) -> List[str]:
        return sorted({d["category"] for d in self.docs})


knowledge_retriever = HybridKnowledgeRetriever(KB_DOCUMENTS)
