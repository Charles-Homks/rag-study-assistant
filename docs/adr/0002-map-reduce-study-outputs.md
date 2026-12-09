# ADR 0002: Map-reduce for summaries, key points and exam packs

**Status:** accepted · **Date:** December 2026

## Context
In version 1, summaries, key points and exam packs were generated from about ten chunks returned by one generic query. On a 150-page document that is roughly 3% of the text, so outputs missed whole topics.

## Decision
Generate study outputs in two stages. The map stage reads every chunk of each selected document in batches of about 3,000 words and writes revision notes, each tagged with the ids of the chunks it came from. The reduce stage turns the notes into a summary, key points or exam questions, keeping the ids. Map notes are cached per document and model in SQLite.

## Consequences
- Every part of a document contributes, and every claim still traces back to a passage.
- The first run on a long document costs one model call per batch; later outputs reuse the notes.
- Exam answers are not generated from the notes: each question runs its own retrieval, so its model answer cites passages specific to it.
