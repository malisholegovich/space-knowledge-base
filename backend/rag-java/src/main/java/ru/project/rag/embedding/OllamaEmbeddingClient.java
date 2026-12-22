package ru.project.rag.embedding;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.List;
import java.util.Map;

@Component
public class OllamaEmbeddingClient {
    private final String url;
    private final String model;
    private final HttpClient httpClient;
    private final ObjectMapper objectMapper;

    public OllamaEmbeddingClient(
            @Value("${rag.embedding.url}") String url,
            @Value("${rag.embedding.model}") String model,
            ObjectMapper objectMapper) {
        this.url = url;
        this.model = model;
        this.objectMapper = objectMapper;
        this.httpClient = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();
    }

    public float[] embed(String text) {
        try {
            String body = objectMapper.writeValueAsString(Map.of("model", model, "input", List.of(text)));
            HttpRequest request = HttpRequest.newBuilder()
                    .uri(URI.create(url))
                    .timeout(Duration.ofSeconds(120))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(body))
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new IllegalStateException("Ollama вернула HTTP " + response.statusCode() + ": " + response.body());
            }
            JsonNode root = objectMapper.readTree(response.body());
            JsonNode vector = root.path("embeddings").path(0);
            if (!vector.isArray() || vector.isEmpty()) {
                throw new IllegalStateException("Ollama не вернула embedding. Проверьте модель и endpoint /api/embed.");
            }
            float[] result = new float[vector.size()];
            for (int i = 0; i < vector.size(); i++) {
                result[i] = (float) vector.get(i).asDouble();
            }
            if (result.length != 1024) {
                throw new IllegalStateException("Ожидалось 1024 измерения от bge-m3, получено: " + result.length);
            }
            return result;
        } catch (Exception e) {
            throw new IllegalStateException("Не удалось создать эмбеддинг через Ollama: " + e.getMessage(), e);
        }
    }
}
