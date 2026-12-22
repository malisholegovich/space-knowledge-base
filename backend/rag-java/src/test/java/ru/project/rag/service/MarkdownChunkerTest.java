package ru.project.rag.service;

import org.junit.jupiter.api.Test;
import ru.project.rag.model.DocumentChunk;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class MarkdownChunkerTest {

    private final MarkdownChunker chunker = new MarkdownChunker();

    @Test
    void shouldExtractTitleAndCreateChunks() {
        String markdown = "# Марс\n\nМарс — четвёртая планета от Солнца.\n\n"
                + "У Марса есть два спутника: Фобос и Деймос.";

        List<DocumentChunk> chunks = chunker.split(
                markdown,
                "solar-system",
                "solar-system/mars.md",
                "/solar-system/mars"
        );

        assertEquals(1, chunks.size());
        assertEquals("Марс", chunks.get(0).articleTitle());
        assertTrue(chunks.get(0).content().contains("Фобос и Деймос"));
    }

    @Test
    void shouldKeepDifferentSectionsSeparate() {
        String markdown = "# Марс\n\n"
                + "## Атмосфера Марса\n\nАтмосфера состоит из углекислого газа.\n\n"
                + "## Пылевые бури\n\nСильные ветры поднимают пыль в атмосферу.";

        List<DocumentChunk> chunks = chunker.split(
                markdown,
                "solar-system",
                "solar-system/mars.md",
                "/solar-system/mars"
        );

        DocumentChunk atmosphere = chunks.stream()
                .filter(chunk -> chunk.content().contains("Атмосфера состоит"))
                .findFirst()
                .orElseThrow();
        DocumentChunk storms = chunks.stream()
                .filter(chunk -> chunk.content().contains("Сильные ветры"))
                .findFirst()
                .orElseThrow();

        assertTrue(atmosphere.content().contains("Раздел: Атмосфера Марса"));
        assertFalse(atmosphere.content().contains("Сильные ветры"));
        assertTrue(storms.content().contains("Раздел: Пылевые бури"));
        assertFalse(storms.content().contains("Атмосфера состоит"));
    }

    @Test
    void shouldKeepParentAndChildHeadings() {
        String markdown = "# Марс\n\n## Атмосфера\n\n### Пылевые бури\n\nВетер поднимает пыль.";

        List<DocumentChunk> chunks = chunker.split(
                markdown,
                "solar-system",
                "solar-system/mars.md",
                "/solar-system/mars"
        );

        assertEquals(1, chunks.size());
        assertTrue(chunks.get(0).content().contains("Атмосфера > Пылевые бури"));
    }

    @Test
    void shouldSplitLongTextIntoSeveralChunks() {
        String markdown = "# Космос\n\n" + "Астрономия изучает Вселенную. ".repeat(150);

        List<DocumentChunk> chunks = chunker.split(
                markdown,
                "universe",
                "universe/space.md",
                "/universe/space"
        );

        assertTrue(chunks.size() > 1);
        assertTrue(chunks.stream().allMatch(chunk -> !chunk.content().isBlank()));
        assertTrue(chunks.stream().allMatch(chunk -> chunk.content().length() <= 1200));
    }

    @Test
    void shouldReplaceImageWithAltTextWithoutKeepingImagePath() {
        String markdown = "# Марс\n\n![Поверхность Марса](mars/photo.jpg)\n\nКрасная планета.";

        List<DocumentChunk> chunks = chunker.split(
                markdown,
                "solar-system",
                "solar-system/mars.md",
                "/solar-system/mars"
        );

        String content = String.join(" ", chunks.stream().map(DocumentChunk::content).toList());
        assertTrue(content.contains("Поверхность Марса"));
        assertFalse(content.contains("mars/photo.jpg"));
    }
}
