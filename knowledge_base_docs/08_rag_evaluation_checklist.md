# RAG Evaluation Checklist

## Build a small evaluation set first
Create 20–50 realistic questions. For each question, record:
- Expected answer or key facts.
- Relevant source document and passage.
- Whether the corpus contains enough information to answer.
- Permission scope / user identity expected for the test.

Include paraphrases, exact keyword questions, multi-hop questions, ambiguous questions, and unanswerable questions.

## Retrieval metrics
- **Precision@k:** How many retrieved results in the top k are relevant?
- **Recall@k:** How many of the known relevant results appear in the top k?
- **MRR:** How highly ranked is the first relevant result?
- **NDCG:** Rewards relevant results appearing higher in the ranked list.

## Answer quality checks
- **Groundedness:** Are claims supported by retrieved evidence?
- **Relevance:** Does the answer address the question?
- **Completeness:** Are important facts missing?
- **Citation correctness:** Do citations point to the passages that support the claims?
- **Abstention:** Does the system avoid guessing when evidence is absent?

## Debug in layers
1. Did ingestion extract the right text?
2. Did chunking preserve the relevant passage?
3. Did retrieval find it?
4. Did ranking put it near the top?
5. Did prompt construction include it?
6. Did generation use it accurately?
7. Did citation mapping preserve provenance?

## Source
Microsoft RAG evaluators: https://learn.microsoft.com/en-us/azure/foundry/concepts/evaluation-evaluators/rag-evaluators
Microsoft retrieval evaluation guidance: https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/rag/rag-information-retrieval
