"""Local CPU-only TF-IDF + Cosine Similarity utility (no LLMs or external embeddings)."""
from collections import OrderedDict
import hashlib
import threading

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.recommendation_constants import INTEREST_SYNONYMS


class TfidfSimilarityService:
    """Computes local TF-IDF cosine similarity between user interest profiles and text."""

    def __init__(self, max_cache_entries: int = 64) -> None:
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._max_cache_entries = max_cache_entries

    @staticmethod
    def build_interest_profile(user_interests: list[str]) -> str:
        terms: list[str] = []
        seen: set[str] = set()
        for raw in user_interests:
            cleaned = raw.strip().lower()
            if not cleaned:
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                terms.append(cleaned)
            for syn in INTEREST_SYNONYMS.get(cleaned, set()):
                s = syn.strip().lower()
                if s and s not in seen:
                    seen.add(s)
                    terms.append(s)
        return " ".join(terms)

    def invalidate_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    @staticmethod
    def _cache_key(prefix: str, profile: str, docs: list[str]) -> str:
        h = hashlib.sha256()
        h.update(prefix.encode("utf-8"))
        h.update(b"|")
        h.update(profile.encode("utf-8"))
        for d in docs:
            h.update(b"|")
            h.update(d[:500].encode("utf-8", errors="ignore"))
        return h.hexdigest()

    def score_documents(
        self,
        user_interests: list[str],
        documents: list[str],
        *,
        max_features: int = 10000,
        cache_prefix: str = "doc",
    ) -> list[float]:
        if not user_interests or not documents:
            return [0.0] * len(documents)

        profile = self.build_interest_profile(user_interests)
        if not profile:
            return [0.0] * len(documents)

        cleaned_docs = [(d or "").strip()[:20000] for d in documents]
        if not any(cleaned_docs):
            return [0.0] * len(documents)

        key = self._cache_key(cache_prefix, profile, cleaned_docs)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return list(self._cache[key])

        try:
            # Score each interest separately and take the max similarity per document
            # so selecting multiple interests does not dilute cosine similarity.
            per_interest_profiles: list[str] = []
            for raw in user_interests:
                p = self.build_interest_profile([raw])
                if p:
                    per_interest_profiles.append(p)
            if not per_interest_profiles:
                return [0.0] * len(documents)

            vectorizer = TfidfVectorizer(
                stop_words="english",
                lowercase=True,
                ngram_range=(1, 2),
                min_df=1,
                max_features=max_features,
                sublinear_tf=True,
            )
            n_prof = len(per_interest_profiles)
            matrix = vectorizer.fit_transform(per_interest_profiles + cleaned_docs)
            sim_matrix = cosine_similarity(matrix[:n_prof], matrix[n_prof:])
            best_sims = sim_matrix.max(axis=0)
            scores = [float(max(0.0, min(1.0, s))) for s in best_sims]
        except ValueError:
            scores = [0.0] * len(documents)

        with self._lock:
            self._cache[key] = scores
            if len(self._cache) > self._max_cache_entries:
                self._cache.popitem(last=False)

        return list(scores)

    def score_segments(
        self,
        user_interests: list[str],
        segment_texts: list[str],
    ) -> list[float]:
        return self.score_documents(
            user_interests,
            segment_texts,
            max_features=5000,
            cache_prefix="seg",
        )


tfidf_similarity_service = TfidfSimilarityService()
