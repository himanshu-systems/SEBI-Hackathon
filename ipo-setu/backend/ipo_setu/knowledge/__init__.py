"""Knowledge layer: read documents of any size, index them, and answer from them with sources.

    readers   any file        -> pages of text, each with a page number and how it was read
    chunker   pages           -> passages that respect headings, clauses and table rows
    embedder  passages        -> vectors (local multilingual model, hosted API, or offline hash)
    store     everything      -> one SQLite file: documents, pages, passages, FTS5, vectors, jobs
    search    a question      -> ranked passages (keyword + vector + exact reference), or nothing
    answer    ranked passages -> sentences that each carry a checked quotation

Two rules hold throughout, and they are the same two the rest of IPO Setu follows:

1. Nothing is dropped silently. If part of a document could not be read, or a search found
   nothing good enough, that is reported as a result, never papered over.
2. A figure is only as good as its source. Every passage keeps the document, page and
   character span it came from, and every quotation is checked against that page.
"""
