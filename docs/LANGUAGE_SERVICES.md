# Language Services

Translation, automatic speech recognition (ASR), and text-to-speech (TTS) are separate tasks with independent quality and failure boundaries.

## Proposed flow
Keep a canonical structured response with stable facts, numbers, dates, citations, and uncertainty. Translation adapts text while preserving anchors. ASR converts optional speech to editable text; users review it. TTS reads the response aloud without changing facts or eligibility. Adapters report language, provider/model version where available, and task-specific quality status.

## Evaluation
IndicTrans2 is a translation candidate; IndicConformer and suitable Indic TTS models are candidates to evaluate, not production selections. Measure each language/task for semantics, names, numerals, scheme terminology, code-switching, accent/noise variation, latency, accessibility, and resource needs.

Do not claim equal support for all 22 scheduled languages until each task and language meets human-reviewed criteria. Publish actual language/task coverage and limitations.

## Privacy and fallback
Obtain clear consent before microphone capture. Process audio transiently where practical; define retention before launch and keep personal content out of logs. Enforce size/duration limits. If service is unavailable or confidence is low, keep text interaction, label source language, and allow correction. Never present uncertain speech/translation as authoritative scheme facts.
