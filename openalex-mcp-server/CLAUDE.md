# OpenAlex MCP Server - Implementation Guide for Claude

## Overview

This MCP server provides Claude with access to OpenAlex, a comprehensive open catalog of scholarly publications. It enables scholarly research, citation analysis, and author profiling.

## Available Tools

### 1. search_works(query, limit)
Search for academic works by title, abstract, or fulltext.

**Parameters:**
- `query` (required): Search terms (e.g., "machine learning", "CRISPR")
- `limit` (optional, default "10"): Number of results (1-25)

**Returns:** List of works with titles, authors, years, citation counts, DOIs

**Example Usage:**
```
User: "Find papers about neural networks published in 2023"
Claude: Call search_works("neural networks 2023", "10")
```

### 2. get_work_details(work_id)
Get detailed information about a specific work.

**Parameters:**
- `work_id` (required): OpenAlex ID (W2741809807) or DOI (10.1038/nature12373)

**Returns:** Complete work metadata including full author list, citations, references, topics

**Example Usage:**
```
User: "Tell me about work W2741809807"
Claude: Call get_work_details("W2741809807")
```

### 3. get_work_authors(work_id)
Get complete author list with institutional affiliations for a work.

**Parameters:**
- `work_id` (required): OpenAlex work ID

**Returns:** All authors with their IDs, ORCIDs, and current affiliations

**Example Usage:**
```
User: "Who wrote this paper and where are they affiliated?"
Claude: Call get_work_authors("W2741809807")
```

### 4. get_citation_network(work_id, depth)
Explore citation relationships around a work.

**Parameters:**
- `work_id` (required): OpenAlex work ID
- `depth` (required): "outgoing" (references), "incoming" (citations), or "both"

**Returns:** Lists of referenced works and/or citing works with authors

**Example Usage:**
```
User: "What papers does this work cite?"
Claude: Call get_citation_network("W2741809807", "outgoing")

User: "Show me papers that cite this work"
Claude: Call get_citation_network("W2741809807", "incoming")
```

### 5. search_authors(name, limit)
Find authors by name.

**Parameters:**
- `name` (required): Author name to search
- `limit` (optional, default "10"): Number of results (1-25)

**Returns:** Author profiles with IDs, publication counts, citation counts, affiliations

**Example Usage:**
```
User: "Find the researcher Jane Smith"
Claude: Call search_authors("Jane Smith", "5")
```

### 6. get_author_details(author_id)
Get comprehensive author profile.

**Parameters:**
- `author_id` (required): OpenAlex ID (A5023888391) or ORCID (0000-0003-1613-5981)

**Returns:** Full profile with works count, citations, current/historical affiliations, yearly metrics

**Example Usage:**
```
User: "Tell me about this author's career"
Claude: Call get_author_details("A5023888391")
```

### 7. get_author_works(author_id, limit, sort)
List an author's publications.

**Parameters:**
- `author_id` (required): OpenAlex author ID
- `limit` (optional, default "10"): Number of results (1-25)
- `sort` (optional, default "cited_by_count"): Sort by "cited_by_count" or "publication_date"

**Returns:** List of works with full metadata

**Example Usage:**
```
User: "What are this author's most cited papers?"
Claude: Call get_author_works("A5023888391", "10", "cited_by_count")

User: "Show me their recent publications"
Claude: Call get_author_works("A5023888391", "10", "publication_date")
```

## Workflow Patterns

### Pattern 1: Paper Discovery and Deep Dive
1. Use `search_works()` to find relevant papers
2. Use `get_work_details()` on interesting results
3. Use `get_work_authors()` to find the research team
4. Use `get_citation_network()` to explore related work

### Pattern 2: Author Research
1. Use `search_authors()` to find the person
2. Use `get_author_details()` for their profile
3. Use `get_author_works()` to see their publications
4. Use `get_citation_network()` on key papers to understand impact

### Pattern 3: Citation Analysis
1. Start with a seed paper (work_id)
2. Use `get_citation_network("outgoing")` to see what it builds on
3. Use `get_work_authors()` on cited works to find key researchers
4. Use `get_citation_network("incoming")` to see who's building on it

### Pattern 4: Research Team Mapping
1. Use `get_work_details()` on a key paper
2. Extract author IDs from the results
3. Use `get_author_details()` on each author
4. Build a picture of the team's institutional affiliations

## ID Format Reference

- **Works**: Start with 'W' (e.g., W2741809807) or use DOI
- **Authors**: Start with 'A' (e.g., A5023888391) or use ORCID
- **Institutions**: Start with 'I' (e.g., I136199984)

## Best Practices

1. **Always use IDs when available**: Names are ambiguous, IDs are precise
2. **Chain queries efficiently**: Get IDs in one call, use them in the next
3. **Respect rate limits**: The free tier allows 100,000 requests/day
4. **Interpret empty results**: No results might mean typos, recent works not indexed yet, or truly no matches
5. **Handle multiple spellings**: Author names vary - search broadly then narrow

## Common User Questions

**"Who wrote this paper?"**
→ Use `get_work_authors(work_id)`

**"What has this author published?"**
→ Use `get_author_works(author_id)`

**"What papers cite this work?"**
→ Use `get_citation_network(work_id, "incoming")`

**"Find papers about X"**
→ Use `search_works(query)`

**"Where does this author work?"**
→ Use `get_author_details(author_id)` and look for last_known_institutions

**"Show me the most influential papers in X field"**
→ Use `search_works(query, limit)` then sort by cited_by_count in results

## Error Handling

- **Work/Author not found**: Verify ID format (W prefix for works, A for authors)
- **API timeout**: Large result sets may be slow; reduce limit parameter
- **Empty results**: Search term might be too specific or use different keywords
- **Rate limit hit**: Wait or set OPENALEX_EMAIL to increase limit

## Data Freshness

- OpenAlex updates daily with new publications
- Citation counts update regularly
- Author affiliations reflect their most recent publications
- Historical data goes back decades but older works have less complete metadata
