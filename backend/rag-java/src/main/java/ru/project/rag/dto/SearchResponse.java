package ru.project.rag.dto;

import ru.project.rag.model.SearchResult;
import java.util.List;

public record SearchResponse(String question, int resultsCount, List<SearchResult> results) {
}
