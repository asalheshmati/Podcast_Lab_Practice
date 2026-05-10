# Article-to-Podcast Converter

An automated podcast generation pipeline focused on adapting written articles and PDFs into short audio episodes.

## Project Scope and Constraints

- Limit maximum complexity: focus on one primary data source type initially, then expand later if time permits.
- Time constraints: complete within the allocated project timeframe.
- Resource limitations: use free-tier APIs where possible, or clearly document API costs.
- Scope boundaries: the MVP should process one source type and generate one audio file.
- Advanced features such as multiple sources, editing, and richer narration are optional enhancements.

## Proposed Structure

1. Data input
2. Content transformation
3. Audio generation

Workflow:

1. Data input: process data coming from a source such as a PDF or internet article.
2. Content transformation: use an LLM to transform, summarize, or restructure the content for audio.
3. Audio generation: generate a single podcast audio file from the processed text.

## What it does

1. Accepts either:
   - a PDF upload
   - an article URL
2. Uses an LLM to adapt the source content into a short podcast script
3. Generates audio from the script
4. Serves the app through a local launcher

## Example Use Case

Content adaptation for education:

- Source: a collection of articles, such as gardening or art history
- Processing: break down the content for a general audience or transform it into a specialist lesson
- Output: educational podcast audio

## Project structure

```text
podcast-studio/
|-- src/
|   |-- data_processor.py
|   |-- llm_processor.py
|   |-- tts_generator.py
|   `-- main.py
|-- requirements.txt
`-- README.md
```

## Setup

1. Create a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set your API key in a `.env` file:

```env
OPENAI_API_KEY=your_key_here
```

If `OPENAI_API_KEY` is not set, the app falls back to local text processing and local speech synthesis where available.

## Run

```bash
python -m src.main
```

The launcher opens your browser automatically and falls back to the next free local port if the preferred port is already in use.

## Demo flow

1. Upload a PDF or paste an article URL.
2. Click generate.
3. Review the adapted podcast script.
4. Listen to or download the generated audio.

## Notes

- The MVP is intentionally constrained to one source document at a time.
- PDF parsing is handled locally.
- Article URLs are fetched with `requests`.
- If the OpenAI API is configured, the pipeline will use it for script generation.
- Without an OpenAI key, the project still runs with local fallbacks for the script step and TTS where available.
