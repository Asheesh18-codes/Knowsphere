import pytest

from app.embedding_service import embed_texts


class FakeVectors:
    def tolist(self):
        return [[0.1, 0.2], [0.3, 0.4]]


class FakeModel:
    def encode(self, texts, *, normalize_embeddings, show_progress_bar):
        assert texts == ["first", "second"]
        assert normalize_embeddings is True
        return FakeVectors()


def test_embeds_texts_in_order():
    assert embed_texts(FakeModel(), ["first", "second"]) == [
        [0.1, 0.2],
        [0.3, 0.4],
    ]


def test_rejects_empty_text():
    with pytest.raises(ValueError, match="cannot be empty"):
        embed_texts(FakeModel(), ["valid text", " "])