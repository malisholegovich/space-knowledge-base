package ru.project.rag.controller;

import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import ru.project.rag.dto.SearchRequest;
import ru.project.rag.dto.SearchResponse;
import ru.project.rag.model.SearchResult;
import ru.project.rag.repository.ChunkRepository;
import ru.project.rag.service.IndexingService;
import ru.project.rag.service.SearchService;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/rag")
public class RagController {
    private final IndexingService indexingService;
    private final SearchService searchService;
    private final ChunkRepository repository;

    public RagController(IndexingService indexingService, SearchService searchService, ChunkRepository repository) {
        this.indexingService = indexingService;
        this.searchService = searchService;
        this.repository = repository;
    }

    @PostMapping("/reindex")
    public IndexingService.IndexingReport reindex() {
        try {
            return indexingService.reindexing();
        } catch (IllegalStateException e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, e.getMessage(), e);
        }
    }

    @PostMapping("/search")
    public SearchResponse search(@Valid @RequestBody SearchRequest request) {
        List<SearchResult> results = searchService.search(request.question(), request.limit());
        return new SearchResponse(request.question(), results.size(), results);
    }

    @GetMapping("/status")
    public Map<String, Object> status() {
        return Map.of("status", "UP", "indexedChunks", repository.count());
    }
}
