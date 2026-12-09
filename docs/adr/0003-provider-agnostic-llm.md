# ADR 0003: Provider-agnostic language model with honest failure

**Status:** accepted · **Date:** December 2026

## Context
Version 1 depended on OpenAI only. During the May 2026 defence preparation, card billing restrictions blocked the API, and the app silently fell back to template output that looked like a broken product.

## Decision
- One adapter speaks the OpenAI-compatible protocol (Gemini, Groq, OpenRouter, Ollama, OpenAI); a second speaks Anthropic's API.
- The default is Gemini's free tier, so anyone can run the project without a payment card. Ollama gives a fully offline option.
- Template fallback is removed. If no model is configured or a call fails, the API returns a clear error (for example "the key was rejected" or "quota exceeded"), and the chat still shows the most relevant retrieved passages.

## Consequences
- A reviewer can run the project in minutes for free.
- Output quality depends on the chosen model; the evaluation harness can be re-run per model.
