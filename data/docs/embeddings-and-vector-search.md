---
id: embeddings-and-vector-search
title: Embeddings and Vector Search
tags: [machine-learning, retrieval, embeddings, search]
license: MIT
synthetic: false
---

# Embeddings and Vector Search

An embedding model maps text, an image or another item to a list of numbers so that similar items end up close
together. Search then becomes a geometric problem: find the stored vectors nearest to the query vector.

## How text embeddings are produced

Most text embedding models are transformer encoders that combine token vectors into one vector for the whole input.
They are trained on pairs that belong together, such as a question and its answer, and learn to bring those closer
than unrelated texts.

Inputs longer than the model's token limit are cut off, often without a warning. Some models expect different prefixes
for queries and documents, and leaving them out lowers quality. Vectors from different models are not comparable, so
changing the model means embedding the whole collection again.

## Similarity measures

Cosine similarity compares direction and ignores length. The dot product includes length. For vectors normalised to
length one, both give the same ranking, and so does Euclidean distance. Use the measure the model was trained with.

Scores have no universal meaning. A cosine of 0.75 can be a strong match for one model and noise for another. Set any
cut-off using labelled examples.

## Exact and approximate search

Exact search compares the query with every vector. It gives perfect recall and is fast enough for tens of thousands of
vectors, sometimes many more. Beyond that, approximate nearest neighbour (ANN) indexes trade a little recall for
speed.

**HNSW** builds a layered graph in which each vector links to neighbours. A search starts in the sparse top layer and
moves towards the query while descending. It has high recall and low latency, but uses a lot of memory and builds
slowly. The parameter M sets links per node, and `ef_search` sets how many candidates are examined.

**IVF** groups vectors into clusters and searches only the clusters nearest to the query. The number of clusters
searched, `nprobe`, controls the trade-off. It builds faster and uses less memory, but the clusters need retraining if
the data changes a lot.

Measure the recall of an ANN index by comparing its results with exact search on a sample of queries.

## Reducing memory

One million vectors of 768 dimensions in 32-bit floats need about 3 GB before index overhead. Scalar quantisation to
8-bit integers cuts this to a quarter with a small loss. Product quantisation splits the vector into parts and stores a
code for each, which saves far more and loses more. Binary quantisation keeps one bit per dimension.

A usual remedy for the loss is to fetch extra candidates with compressed vectors and rescore them with the full ones.

## Filtering

Queries often combine similarity with a condition such as language or access rights. Filtering after the search can
leave too few results if most neighbours are excluded. Filtering first and then scanning is accurate but slow for
large subsets. Many vector databases apply the filter while walking the index.

Apply access control inside the search engine and not in the prompt or the user interface.

## Dense and lexical search

Embeddings match meaning, so "cancel my plan" finds "end a subscription". They are weaker on exact strings such as
error codes, part numbers and rare names. Lexical ranking with BM25 has the opposite profile: it scores shared terms,
weighted by rarity and adjusted for document length, and misses synonyms.

Hybrid search runs both. Their scores have different scales, so adding them directly is unreliable. Reciprocal rank
fusion (RRF) uses only positions: each list contributes 1/(k + rank) to an item, with k often set to 60. Items ranked
well in both lists rise to the top.

## Reranking

A cross-encoder reads the query and one candidate together and returns a relevance score. It is more accurate than
comparing separate vectors, but too slow for a whole collection. Retrieve perhaps 50 candidates cheaply, then rerank
them and keep the best few. A reranker cannot recover a document that the first stage missed.
