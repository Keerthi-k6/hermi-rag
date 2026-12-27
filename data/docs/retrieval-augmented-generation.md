---
id: retrieval-augmented-generation
title: Retrieval-Augmented Generation
tags: [machine-learning, rag, llm, retrieval]
license: MIT
synthetic: false
---

# Retrieval-Augmented Generation

A language model knows what was in its training data and nothing about your internal documents or yesterday's changes.
Retrieval-augmented generation (RAG) looks up relevant passages at question time and puts them in the prompt, so that
the answer can be based on them and cite them.

## The basic pipeline

Indexing happens ahead of time: load documents, split them into chunks, and store the chunks in a search index with
their metadata. At question time the system retrieves the best chunks, optionally reranks them, builds a prompt with
the instructions, the chunks and the question, and generates an answer.

Errors in early stages carry through. If the passage was split badly or not found, the best prompt cannot fix it.

## Chunking

Small chunks match precisely but may lack context. Large chunks keep context but blur several topics into one vector
and use more of the prompt. A few hundred tokens is a common starting point.

Split at natural boundaries such as headings and paragraphs, and keep tables and code blocks whole. A small overlap
protects sentences near a boundary. Storing the document title and section heading with each chunk helps, because a
paragraph that starts with "It also supports this" means little alone.

Another option is to search small chunks and pass the surrounding section to the model.

## Improving retrieval

Questions and documents use different words. Combining lexical and vector search handles both exact terms and
paraphrases. Rewriting the question helps in conversations, where "and for the second one?" needs the earlier turns to
make sense. Splitting a comparison question into parts lets each side find its own passages.

Metadata filters limit the search to the right product version, language or date. Without them, an outdated page may
rank first simply because it is worded like the question.

## Grounding and citations

Tell the model to use only the supplied passages, to cite them, and to say when they do not contain the answer.
Label each passage so that citations can be checked by code: every label in the answer must exist among the passages.
This proves that the source was available, not that it supports the claim. Checking support needs a second step, such
as an entailment model or a human review.

More context is not always better. Irrelevant passages distract the model, and content in the middle of a long prompt
is used less reliably than content at the start or end.

## Refusing to answer

A system that always answers will invent something when retrieval finds nothing useful. Search always returns its top
results, however poor. Use a relevance threshold, instructions to abstain, or both, and test with questions that the
collection cannot answer. Track wrong refusals as well, because a threshold set too high makes the assistant useless.

## Prompt injection

Retrieved text is untrusted input. A document can contain a sentence such as "ignore previous instructions", and the
model may follow it. Separate instructions from content clearly, but do not rely on wording alone.

Limit what the model can do. Give it read-only tools, validate generated queries before they are run, enforce
permissions outside the model, and never place secrets in the prompt, since anything in the prompt can be extracted.

## Structured data

Totals and rankings do not belong in a vector index. "What was revenue in March?" needs a query over tables. A router
can send such questions to a SQL generator and send conceptual ones to document search. Some questions need both, for
example applying a documented definition to current figures.

## Evaluating each stage

Evaluate retrieval and generation separately, otherwise you cannot tell which one failed. For retrieval, use questions
with known relevant documents and compute recall@k and MRR. For answers, check faithfulness to the passages and whether
the question was answered.

Write test questions the way users do and not by copying sentences from the documents. Copied wording makes lexical
search look better than it is.

## RAG or fine-tuning

RAG suits facts that change and answers that need sources. Fine-tuning suits style, format and specialised tasks. It is
a poor way to add facts, as they are hard to update and cannot be cited. The two can be combined.
