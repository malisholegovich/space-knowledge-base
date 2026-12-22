
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS rag_chunks (
                                          id BIGSERIAL PRIMARY KEY,
                                          article_title TEXT NOT NULL,
                                          category TEXT NOT NULL,
                                          source_path TEXT NOT NULL,
                                          source_url TEXT NOT NULL,
                                          chunk_index INTEGER NOT NULL,
                                          content TEXT NOT NULL,
                                          embedding VECTOR(1024) NOT NULL,
                                          created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                          UNIQUE (source_path, chunk_index)
);

ALTER TABLE rag_chunks
    ADD COLUMN IF NOT EXISTS search_vector TSVECTOR
        GENERATED ALWAYS AS (
            to_tsvector(
                    'russian'::regconfig,
                    COALESCE(article_title, '') || ' ' || COALESCE(content, '')
            )
            ) STORED;

CREATE INDEX IF NOT EXISTS idx_rag_chunks_embedding
    ON rag_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_source_path
    ON rag_chunks(source_path);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_search_vector
    ON rag_chunks USING GIN (search_vector);
