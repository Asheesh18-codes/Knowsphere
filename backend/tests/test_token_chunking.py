from types import SimpleNamespace
import pytest
from transformers import AutoTokenizer
from app.chunk_builder import build_chunks
from app.embedding_service import EMBEDDING_MODEL
from app.postgres_document_service import _parse_document, tokenize_document_sections


@pytest.fixture(scope='module')
def model():
    try:
        tokenizer = AutoTokenizer.from_pretrained(EMBEDDING_MODEL, local_files_only=True, use_fast=True)
    except OSError:
        pytest.skip('The local embedding tokenizer is not cached')
    return SimpleNamespace(tokenizer=tokenizer, max_seq_length=256)


@pytest.mark.parametrize('name,text', [
    ('notes.txt', ' '.join(f'token{i:04d}' for i in range(450))),
    ('99_notes.md', '# Title\n\n## Long section\n' + ' '.join(f'token{i:04d}' for i in range(450))),
])
def test_long_sections_fit_model_and_cover_all_tokens(model, name, text):
    _, _, sections, _, _ = _parse_document(name, text.encode('utf-8'))
    split = tokenize_document_sections(sections, model)
    chunks = build_chunks(split, version='token-v2')
    assert len(chunks) > 1
    assert all(len(model.tokenizer(chunk['embedding_text'], truncation=False)['input_ids']) <= model.max_seq_length for chunk in chunks)
    assert all(any(f'token{i:04d}' in chunk['text'] for chunk in chunks) for i in range(450))
    assert all(chunk['chunking_version'] == 'token-v2' for chunk in chunks)


def test_pdf_page_numbers_survive_token_splitting(model):
    section = {'filename':'report.pdf','document_title':'Report','heading':'Page 2','section_order':1,'text':' '.join(f'word{i}' for i in range(350)), 'page_number':2}
    chunks = tokenize_document_sections([section], model)
    assert len(chunks) > 1 and all(chunk['page_number'] == 2 for chunk in chunks)
