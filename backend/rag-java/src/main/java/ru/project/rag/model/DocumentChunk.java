package ru.project.rag.model;

public record DocumentChunk(
        String articleTitle,
        String category,
        String sourcePath,
        String sourceUrl,
        int chunkIndex,
        String content
) {
}
