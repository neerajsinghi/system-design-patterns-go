# videogen

Turns the `conversation.md` script in a pattern, scenario or comparison folder into a narrated MP4. Two engineers talk the topic through:

- **Maya** is a senior engineer, voiced by macOS Samantha.
- **Arjun** is a backend engineer, voiced by macOS Rishi.

While they talk, the screen shows a title card, a list of key points or one of the Mermaid diagrams from the folder's `README.md`, with subtitles underneath.

The videos are not committed, because they would make every clone hundreds of megabytes larger. They are published as assets of the [`videos` release](https://github.com/neerajsinghi/system-design-patterns-go/releases/tag/videos), and each page links to its video and its script.

## Script format

```markdown
# Kafka vs RabbitMQ

*One line of intro text, shown on GitHub only. Anything before the first scene is ignored by the renderer.*

## The question
<!-- show: title -->
**Arjun:** Opening question that sets up the problem.

**Maya:** Answer.

## How Kafka stores messages
<!-- show: diagram 1 -->
**Maya:** Talks through the first Mermaid diagram in README.md.

## Trade-offs
<!-- show: points -->
- Two to five short points, at most 80 characters each
- They appear on screen while this scene plays
**Arjun:** ...
```

Rules, all enforced by `videogen.py check`:

- Each `##` heading is a scene, and its heading appears at the top of the frame.
- Each scene must have exactly one `show` directive:
  - `title` shows a title card.
  - `points` shows the bullet list that follows it.
  - `diagram N` shows the Nth Mermaid block of the README, counting from 1.
- Every dialogue line starts with `**Maya:**` or `**Arjun:**`, takes one paragraph, and is at most 90 words. Both speakers must talk.
- There must be at least three scenes.

The renderer also changes how some terms are spoken, but not how they are written in the subtitles. For example, it says "sequel" for SQL and "engine X" for NGINX. The `PRONOUNCE` table in `videogen.py` lists them all.

## Running it

You need the following on macOS:

- Python 3 with Pillow
- `ffmpeg`
- the built-in `say` command
- [mermaid-cli](https://github.com/mermaid-js/mermaid-cli) (`mmdc`)

To use an already-installed Chrome rather than letting mmdc download its own, pass a puppeteer config:

```bash
echo '{"executablePath":"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"}' > /tmp/pp.json
```

Validate every script without rendering anything:

```bash
python3 tools/videogen/videogen.py check
```

Render one video:

```bash
python3 tools/videogen/videogen.py render comparisons/kafka-vs-rabbitmq --puppeteer /tmp/pp.json
```

Render every video, skipping ones already built:

```bash
python3 tools/videogen/videogen.py render --skip-existing --puppeteer /tmp/pp.json
```

Videos are written to `build/videos/`, which git ignores. Each file is named after its folder, for example `comparisons--kafka-vs-rabbitmq.mp4`.
