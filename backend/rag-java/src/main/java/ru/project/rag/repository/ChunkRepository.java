
package ru.project.rag.repository;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import ru.project.rag.model.DocumentChunk;
import ru.project.rag.model.SearchResult;

import java.util.List;
import java.util.stream.Collectors;
import java.util.stream.IntStream;

@Repository
public class ChunkRepository {

    private static final int RRF_CONSTANT = 60;

    private final JdbcTemplate jdbcTemplate;

    public ChunkRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public void deleteBySourcePath(String sourcePath) {
        jdbcTemplate.update(
                "DELETE FROM rag_chunks WHERE source_path = ?",
                sourcePath
        );
    }

    public void save(DocumentChunk chunk, float[] embedding) {
        String sql = """
                INSERT INTO rag_chunks(
                    article_title,
                    category,
                    source_path,
                    source_url,
                    chunk_index,
                    content,
                    embedding
                )
                VALUES (?, ?, ?, ?, ?, ?, CAST(? AS vector))
                ON CONFLICT (source_path, chunk_index)
                DO UPDATE SET
                    article_title = EXCLUDED.article_title,
                    category = EXCLUDED.category,
                    source_url = EXCLUDED.source_url,
                    content = EXCLUDED.content,
                    embedding = EXCLUDED.embedding
                """;

        jdbcTemplate.update(
                sql,
                chunk.articleTitle(),
                chunk.category(),
                chunk.sourcePath(),
                chunk.sourceUrl(),
                chunk.chunkIndex(),
                chunk.content(),
                toVectorLiteral(embedding)
        );
    }

    public List<SearchResult> search(
            float[] embedding,
            String question,
            int candidateLimit,
            int resultLimit
    ) {
        String sql = """
                WITH vector_candidates AS (
                    SELECT
                        id,
                        ROW_NUMBER() OVER (
                            ORDER BY embedding <=> CAST(? AS vector)
                        ) AS rank
                    FROM rag_chunks
                    ORDER BY embedding <=> CAST(? AS vector)
                    LIMIT ?
                ),
                search_query AS (
                    SELECT websearch_to_tsquery(
                        'russian'::regconfig,
                        ?
                    ) AS query
                ),
                text_candidates AS (
                    SELECT
                        r.id,
                        ROW_NUMBER() OVER (
                            ORDER BY ts_rank_cd(
                                r.search_vector,
                                q.query
                            ) DESC
                        ) AS rank
                    FROM rag_chunks r
                    CROSS JOIN search_query q
                    WHERE r.search_vector @@ q.query
                    ORDER BY ts_rank_cd(
                        r.search_vector,
                        q.query
                    ) DESC
                    LIMIT ?
                ),
                combined_results AS (
                    SELECT
                        id,
                        1.0 / (? + rank) AS score
                    FROM vector_candidates

                    UNION ALL

                    SELECT
                        id,
                        1.0 / (? + rank) AS score
                    FROM text_candidates
                ),
                ranked_results AS (
                    SELECT
                        id,
                        SUM(score) AS score
                    FROM combined_results
                    GROUP BY id
                )
                SELECT
                    r.article_title,
                    r.category,
                    r.source_path,
                    r.source_url,
                    r.content,
                    rr.score
                FROM ranked_results rr
                JOIN rag_chunks r ON r.id = rr.id
                ORDER BY rr.score DESC
                LIMIT ?
                """;

        String vector = toVectorLiteral(embedding);

        return jdbcTemplate.query(
                sql,
                (rs, rowNum) -> new SearchResult(
                        rs.getString("article_title"),
                        rs.getString("category"),
                        rs.getString("source_path"),
                        rs.getString("source_url"),
                        rs.getString("content"),
                        rs.getDouble("score")
                ),
                vector,
                vector,
                candidateLimit,
                question,
                candidateLimit,
                RRF_CONSTANT,
                RRF_CONSTANT,
                resultLimit
        );
    }

    public int count() {
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM rag_chunks",
                Integer.class
        );

        return count == null ? 0 : count;
    }

    private String toVectorLiteral(float[] vector) {
        return "[" + IntStream.range(0, vector.length)
                .mapToObj(i -> Float.toString(vector[i]))
                .collect(Collectors.joining(",")) + "]";
    }
}
