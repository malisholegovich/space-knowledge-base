package ru.project.rag.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import ru.project.rag.embedding.OllamaEmbeddingClient;
import ru.project.rag.model.DocumentChunk;
import ru.project.rag.repository.ChunkRepository;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;

@Service
public class IndexingService {

    private final Path documentsPath;
    private final MarkdownChunker chunker;
    private final OllamaEmbeddingClient embeddingClient;
    private final ChunkRepository repository;

    public IndexingService(
            @Value("${rag.documents-path}") String documentsPath,
            MarkdownChunker chunker,
            OllamaEmbeddingClient embeddingClient,
            ChunkRepository repository
    ) {
        this.documentsPath = Path.of(documentsPath).toAbsolutePath().normalize();
        this.chunker = chunker;
        this.embeddingClient = embeddingClient;
        this.repository = repository;
    }

    public IndexingReport reindexing() {
        if (!Files.isDirectory(documentsPath)) {
            throw new IllegalStateException(
                    "Папка с Markdown-документами не найдена: " + documentsPath
            );
        }

        AtomicInteger articleCount = new AtomicInteger();
        AtomicInteger chunkCount = new AtomicInteger();

        try (Stream<Path> paths = Files.walk(documentsPath)) {
            List<Path> files = paths
                    .filter(Files::isRegularFile)
                    .filter(path -> path.getFileName().toString().toLowerCase().endsWith(".md"))
                    .filter(path -> !containsHiddenDirectory(documentsPath.relativize(path)))
                    .filter(path -> !isServicePage(documentsPath.relativize(path)))
                    .sorted()
                    .toList();

            for (Path file : files) {
                String markdown = Files.readString(file, StandardCharsets.UTF_8);
                String relativePath = documentsPath.relativize(file)
                        .toString()
                        .replace('\\', '/');
                String category = categoryFrom(relativePath);
                String sourceUrl = "/" + relativePath.replaceFirst("(?i)\\.md$", "");

                List<DocumentChunk> chunks = chunker.split(
                        markdown,
                        category,
                        relativePath,
                        sourceUrl
                );

                repository.deleteBySourcePath(relativePath);
                for (DocumentChunk chunk : chunks) {
                    repository.save(chunk, embeddingClient.embed(chunk.content()));
                    chunkCount.incrementAndGet();
                }
                articleCount.incrementAndGet();
            }

            return new IndexingReport(
                    articleCount.get(),
                    chunkCount.get(),
                    repository.count()
            );
        } catch (IOException e) {
            throw new IllegalStateException(
                    "Ошибка чтения Markdown-файлов: " + e.getMessage(),
                    e
            );
        }
    }

    private boolean containsHiddenDirectory(Path relativePath) {
        for (Path part : relativePath) {
            if (part.toString().startsWith(".")) {
                return true;
            }
        }
        return false;
    }

    private boolean isServicePage(Path relativePath) {
        if (relativePath.getNameCount() != 1) {
            return false;
        }
        String name = relativePath.getFileName().toString().toLowerCase();
        return name.equals("index.md") || name.equals("assistant.md");
    }

    private String categoryFrom(String relativePath) {
        int separator = relativePath.indexOf('/');
        return separator < 0 ? "Общее" : relativePath.substring(0, separator);
    }

    public record IndexingReport(
            int articlesProcessed,
            int chunksCreated,
            int totalChunksInDatabase
    ) {
    }
}
