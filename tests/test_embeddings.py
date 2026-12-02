import numpy as np

from app.embeddings import HashingEmbedder, cosine_similarity


def test_embedding_is_deterministic():
    embedder = HashingEmbedder(dimension=64)
    v1 = embedder.embed("def add(a, b): return a + b")
    v2 = embedder.embed("def add(a, b): return a + b")
    assert np.array_equal(v1, v2)


def test_embedding_dimension():
    embedder = HashingEmbedder(dimension=64)
    v = embedder.embed("some code")
    assert v.shape == (64,)


def test_similar_texts_have_higher_similarity_than_unrelated_ones():
    embedder = HashingEmbedder(dimension=128)
    base = embedder.embed("def calculate_total_price(price, quantity, customer_type): return price * quantity")
    similar = embedder.embed("def calculate_total_price(price, quantity): return price * quantity * 2")
    unrelated = embedder.embed("import os\nclass Logger:\n    def write(self, msg): pass")

    sim_close = cosine_similarity(base, similar)
    sim_far = cosine_similarity(base, unrelated)
    assert sim_close > sim_far


def test_empty_text_returns_zero_vector():
    embedder = HashingEmbedder(dimension=32)
    v = embedder.embed("")
    assert np.all(v == 0)
