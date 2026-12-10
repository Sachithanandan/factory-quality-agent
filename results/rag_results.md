# RAG comparison (30 questions, 20 SOPs)

Sorted by recall@5, then MRR.

| Chunking | Chunks | Retriever | Recall@1 | Recall@5 | MRR |
|---|---|---|---|---|---|
| heading | 80 | dense[tfidf-char] | 0.933 | 1.0 | 0.967 |
| whole | 20 | dense[tfidf-char] | 0.9 | 1.0 | 0.95 |
| words-40 | 56 | dense[tfidf-char] | 0.9 | 1.0 | 0.95 |
| words-80 | 29 | dense[tfidf-char] | 0.9 | 1.0 | 0.95 |
| words-160 | 20 | dense[tfidf-char] | 0.9 | 1.0 | 0.95 |
| words-80 | 29 | hybrid[bm25+dense[tfidf-word]] | 0.9 | 1.0 | 0.942 |
| words-80 | 29 | hybrid[bm25+dense[tfidf-char]] | 0.9 | 1.0 | 0.942 |
| whole | 20 | bm25 | 0.933 | 0.967 | 0.95 |
| whole | 20 | hybrid[bm25+dense[tfidf-word]] | 0.933 | 0.967 | 0.95 |
| whole | 20 | hybrid[bm25+dense[tfidf-char]] | 0.933 | 0.967 | 0.95 |
| words-40 | 56 | hybrid[bm25+dense[tfidf-char]] | 0.933 | 0.967 | 0.95 |
| words-160 | 20 | bm25 | 0.933 | 0.967 | 0.95 |
| words-160 | 20 | hybrid[bm25+dense[tfidf-word]] | 0.933 | 0.967 | 0.95 |
| words-160 | 20 | hybrid[bm25+dense[tfidf-char]] | 0.933 | 0.967 | 0.95 |
| words-40 | 56 | bm25 | 0.9 | 0.967 | 0.933 |
| words-40 | 56 | hybrid[bm25+dense[tfidf-word]] | 0.9 | 0.967 | 0.933 |
| words-80 | 29 | bm25 | 0.9 | 0.967 | 0.933 |
| heading | 80 | hybrid[bm25+dense[tfidf-word]] | 0.867 | 0.967 | 0.917 |
| heading | 80 | hybrid[bm25+dense[tfidf-char]] | 0.867 | 0.967 | 0.911 |
| heading | 80 | bm25 | 0.833 | 0.967 | 0.894 |
| whole | 20 | dense[tfidf-word] | 0.8 | 0.967 | 0.883 |
| heading | 80 | dense[tfidf-word] | 0.8 | 0.967 | 0.883 |
| words-40 | 56 | dense[tfidf-word] | 0.8 | 0.967 | 0.883 |
| words-80 | 29 | dense[tfidf-word] | 0.8 | 0.967 | 0.883 |
| words-160 | 20 | dense[tfidf-word] | 0.8 | 0.967 | 0.883 |
