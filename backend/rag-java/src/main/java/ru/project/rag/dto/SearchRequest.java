package ru.project.rag.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;

public record SearchRequest(
        @NotBlank(message = "Вопрос не должен быть пустым") String question,
        @Min(1) @Max(20) Integer limit
) {
}
