package ru.project.rag.service;

import org.commonmark.node.Node;
import org.commonmark.parser.Parser;
import org.commonmark.renderer.text.TextContentRenderer;
import org.springframework.stereotype.Component;
import ru.project.rag.model.DocumentChunk;

import java.text.BreakIterator;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Component
public class MarkdownChunker {

    private static final int MAX_CHARS = 1200;
    private static final int OVERLAP_CHARS = 180;

    private static final Pattern TITLE_PATTERN =
            Pattern.compile("(?m)^#\\s+(.+?)\\s*#*\\s*$");
    private static final Pattern HEADING_PATTERN =
            Pattern.compile("^(#{1,6})[\\t ]+(.+?)\\s*#*[\\t ]*$");
    private static final Pattern FRONT_MATTER_PATTERN =
            Pattern.compile("(?s)\\A---\\R.*?\\R---\\R?");
    private static final Pattern IMAGE_PATTERN =
            Pattern.compile("!\\[([^\\]]*)\\](?:\\([^)]*\\)|\\[[^]]*\\])");

    private final Parser parser = Parser.builder().build();
    private final TextContentRenderer renderer = TextContentRenderer.builder().build();

    public List<DocumentChunk> split(
            String markdown,
            String category,
            String sourcePath,
            String sourceUrl
    ) {
        String preparedMarkdown = prepareMarkdown(markdown == null ? "" : markdown);
        String title = extractTitle(preparedMarkdown, sourcePath);
        List<Section> sections = splitIntoSections(preparedMarkdown, title);
        List<DocumentChunk> chunks = new ArrayList<>();

        for (Section section : sections) {
            String text = renderMarkdown(section.markdown());
            if (text.isBlank()) {
                continue;
            }

            String prefix = section.headingPath().isBlank()
                    ? ""
                    : "Раздел: " + section.headingPath() + "\n\n";
            int contentLimit = Math.max(100, MAX_CHARS - prefix.length());

            for (String piece : splitText(text, contentLimit)) {
                String content = prefix + piece;
                if (!content.isBlank()) {
                    chunks.add(new DocumentChunk(
                            title,
                            category,
                            sourcePath,
                            sourceUrl,
                            chunks.size(),
                            content.trim()
                    ));
                }
            }
        }

        return chunks;
    }

    private String prepareMarkdown(String markdown) {
        String prepared = FRONT_MATTER_PATTERN.matcher(markdown).replaceFirst("");
        prepared = IMAGE_PATTERN.matcher(prepared).replaceAll("$1");
        prepared = prepared.replaceAll("(?is)<img\\b[^>]*>", "");
        return prepared.replace("\r\n", "\n").replace('\r', '\n');
    }

    private String extractTitle(String markdown, String sourcePath) {
        Matcher matcher = TITLE_PATTERN.matcher(markdown);
        if (matcher.find()) {
            String title = renderMarkdown(matcher.group(1)).replace('\n', ' ').trim();
            if (!title.isBlank()) {
                return title;
            }
        }
        return fileTitle(sourcePath);
    }

    private List<Section> splitIntoSections(String markdown, String articleTitle) {
        List<Section> sections = new ArrayList<>();
        List<Heading> headingStack = new ArrayList<>();
        StringBuilder sectionBody = new StringBuilder();
        String currentHeadingPath = "";

        for (String line : markdown.split("\\n", -1)) {
            Matcher matcher = HEADING_PATTERN.matcher(line);

            if (matcher.matches()) {
                addSection(sections, currentHeadingPath, sectionBody);

                int level = matcher.group(1).length();
                String headingText = renderMarkdown(matcher.group(2))
                        .replace('\n', ' ')
                        .trim();

                while (!headingStack.isEmpty()
                        && headingStack.get(headingStack.size() - 1).level() >= level) {
                    headingStack.remove(headingStack.size() - 1);
                }

                headingStack.add(new Heading(level, headingText));
                currentHeadingPath = buildHeadingPath(headingStack, articleTitle);
            } else {
                sectionBody.append(line).append('\n');
            }
        }

        addSection(sections, currentHeadingPath, sectionBody);
        return sections;
    }

    private String buildHeadingPath(List<Heading> headings, String articleTitle) {
        return headings.stream()
                .filter(heading -> !(heading.level() == 1
                        && heading.text().equalsIgnoreCase(articleTitle)))
                .map(Heading::text)
                .filter(text -> !text.isBlank())
                .reduce((first, second) -> first + " > " + second)
                .orElse("");
    }

    private void addSection(List<Section> sections, String headingPath, StringBuilder body) {
        String markdown = body.toString().trim();
        if (!markdown.isBlank()) {
            sections.add(new Section(headingPath, markdown));
        }
        body.setLength(0);
    }

    private String renderMarkdown(String markdown) {
        Node document = parser.parse(markdown);
        return renderer.render(document)
                .replace("\r\n", "\n")
                .replace('\r', '\n')
                .replaceAll("[\\t ]+", " ")
                .replaceAll(" *\\n *", "\n")
                .replaceAll("\\n(?=[*+\\-]\\s+)", "\n\n")
                .replaceAll("\\n(?=\\d+[.)]\\s+)", "\n\n")
                .replaceAll("\\n{3,}", "\n\n")
                .trim();
    }

    private List<String> splitText(String text, int maxChars) {
        List<String> result = new ArrayList<>();
        List<String> current = new ArrayList<>();
        int currentLength = 0;

        String[] paragraphs = text.split("\\n\\s*\\n");
        for (String paragraph : paragraphs) {
            String value = paragraph.trim();
            if (value.isEmpty()) {
                continue;
            }

            for (String sentence : splitIntoSentences(value)) {
                if (sentence.length() > maxChars) {
                    flush(current, result);
                    currentLength = 0;
                    splitLongText(sentence, result, maxChars);
                    continue;
                }

                int separatorLength = current.isEmpty() ? 0 : 2;
                if (currentLength + separatorLength + sentence.length() <= maxChars) {
                    current.add(sentence);
                    currentLength += separatorLength + sentence.length();
                    continue;
                }

                List<String> overlap = getOverlap(current);
                flush(current, result);
                currentLength = 0;

                int overlapLength = calculateLength(overlap);
                if (overlapLength > 0
                        && overlapLength + 2 + sentence.length() <= maxChars) {
                    current.addAll(overlap);
                    currentLength = overlapLength;
                }

                current.add(sentence);
                currentLength += (currentLength == 0 ? 0 : 2) + sentence.length();
            }
        }

        flush(current, result);
        return result;
    }

    private List<String> splitIntoSentences(String paragraph) {
        List<String> sentences = new ArrayList<>();
        BreakIterator iterator = BreakIterator.getSentenceInstance(Locale.forLanguageTag("ru"));
        iterator.setText(paragraph);

        int start = iterator.first();
        for (int end = iterator.next(); end != BreakIterator.DONE;
             start = end, end = iterator.next()) {
            String sentence = paragraph.substring(start, end).trim();
            if (!sentence.isEmpty()) {
                sentences.add(sentence);
            }
        }

        if (sentences.isEmpty()) {
            sentences.add(paragraph);
        }
        return sentences;
    }

    private List<String> getOverlap(List<String> parts) {
        List<String> overlap = new ArrayList<>();
        int length = 0;

        for (int i = parts.size() - 1; i >= 0; i--) {
            String part = parts.get(i);
            int addedLength = part.length() + (overlap.isEmpty() ? 0 : 2);
            if (length + addedLength > OVERLAP_CHARS) {
                break;
            }
            overlap.add(0, part);
            length += addedLength;
        }
        return overlap;
    }

    private int calculateLength(List<String> parts) {
        if (parts.isEmpty()) {
            return 0;
        }
        return parts.stream().mapToInt(String::length).sum() + (parts.size() - 1) * 2;
    }

    private void flush(List<String> current, List<String> result) {
        if (!current.isEmpty()) {
            result.add(String.join("\n\n", current).trim());
            current.clear();
        }
    }

    private void splitLongText(String text, List<String> result, int maxChars) {
        StringBuilder part = new StringBuilder();

        for (String word : text.split("\\s+")) {
            if (word.isEmpty()) {
                continue;
            }

            if (word.length() > maxChars) {
                if (!part.isEmpty()) {
                    result.add(part.toString());
                    part.setLength(0);
                }
                for (int start = 0; start < word.length(); start += maxChars) {
                    result.add(word.substring(start, Math.min(start + maxChars, word.length())));
                }
                continue;
            }

            int separatorLength = part.isEmpty() ? 0 : 1;
            if (part.length() + separatorLength + word.length() > maxChars) {
                result.add(part.toString());
                part.setLength(0);
            }

            if (!part.isEmpty()) {
                part.append(' ');
            }
            part.append(word);
        }

        if (!part.isEmpty()) {
            result.add(part.toString());
        }
    }

    private String fileTitle(String path) {
        String name = path.replace('\\', '/');
        name = name.substring(name.lastIndexOf('/') + 1);
        return name.replaceFirst("(?i)\\.md$", "").replace('-', ' ');
    }

    private record Heading(int level, String text) {
    }

    private record Section(String headingPath, String markdown) {
    }
}
