
package ru.project.rag.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import ru.project.rag.embedding.OllamaEmbeddingClient;
import ru.project.rag.model.SearchResult;
import ru.project.rag.repository.ChunkRepository;

import java.util.List;

@Service
public class SearchService {

    private final OllamaEmbeddingClient embeddingClient;
    private final ChunkRepository repository;
    private final int defaultLimit;

    public SearchService(
            OllamaEmbeddingClient embeddingClient,
            ChunkRepository repository,
            @Value("${rag.search.top-k:5}") int defaultLimit
    ) {
        this.embeddingClient = embeddingClient;
        this.repository = repository;
        this.defaultLimit = defaultLimit;
    }

    public List<SearchResult> search(
            String question,
            Integer requestedLimit
    ) {
        if (question == null || question.isBlank()) {
            throw new IllegalArgumentException(
                    "Поисковый запрос не может быть пустым"
            );
        }

        int limit = requestedLimit == null || requestedLimit <= 0
                ? defaultLimit
                : Math.min(requestedLimit, 20);

        int candidateLimit = Math.min(
                Math.max(limit * 5, 30),
                100
        );

        float[] vector = embeddingClient.embed(question);

        return repository.search(
                vector,
                question,
                candidateLimit,
                limit
        );
    }
}
