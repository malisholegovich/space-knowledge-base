package ru.project.rag.model;

public record SearchResult(
        String articleTitle,
        String category,
        String sourcePath,
        String sourceUrl,
        String content,
        double score
) {
}
