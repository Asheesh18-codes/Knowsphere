"""Deterministic tokenizer for isolated API and browser tests."""
import re


class TestTokenizer:
    def __call__(self, text, add_special_tokens=True, return_offsets_mapping=False, truncation=False):
        offsets = [match.span() for match in re.finditer(r"\w+|[^\w\s]", text)]
        ids = [1] * len(offsets)
        if add_special_tokens:
            ids = [101, *ids, 102]
        result = {'input_ids': ids}
        if return_offsets_mapping:
            result['offset_mapping'] = offsets
        return result


class TestEmbeddingModel:
    tokenizer = TestTokenizer()
    max_seq_length = 256
