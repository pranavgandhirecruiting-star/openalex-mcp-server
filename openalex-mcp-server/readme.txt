OpenAlex MCP Server

A Model Context Protocol (MCP) server that provides access to OpenAlex, a comprehensive open catalog of scholarly works, authors, institutions, and their connections.

## Purpose

This MCP server enables AI assistants to search and retrieve scholarly publication data, including:
- Academic works (papers, books, datasets)
- Author profiles and affiliations
- Citation networks and relationships
- Publication metrics and trends

## Features

### Current Implementation

- **`search_works`** - Search for academic papers by title, abstract, or fulltext
- **`get_work_details`** - Get detailed information about a specific work
- **`get_work_authors`** - Retrieve the complete author list with affiliations for a work
- **`get_citation_network`** - Explore citation relationships (referenced works and citing works)
- **`search_authors`** - Find authors by name with their profiles
- **`get_author_details`** - Get comprehensive author information including metrics and affiliation history
- **`get_author_works`** - List an author's publications sorted by citations or date

## Prerequisites

- Docker Desktop with MCP Toolkit enabled
- Docker MCP CLI plugin (`docker mcp` command)
- (Optional) OpenAlex email for higher rate limits (10 req/sec vs 1 req/sec)
- (Optional) OpenAlex Premium API key for additional features

## Installation

See the step-by-step instructions provided with the files.

## Usage Examples

In Claude Desktop, you can ask:

### Work Searches
- "Find recent papers about machine learning in healthcare"
- "Search for works about CRISPR gene editing"
- "What are the most cited papers on climate change from 2023?"

### Work Details
- "Get details about work W2741809807"
- "Show me the authors of DOI 10.1038/nature12373"
- "What papers does work W2741809807 cite?"

### Citation Networks
- "Show me the citation network for W2741809807"
- "What papers cite this work?"
- "Get both incoming and outgoing citations for this paper"

### Author Searches
- "Find author profiles for Jane Smith"
- "Search for researchers named Geoffrey Hinton"

### Author Details
- "Get details about author A5023888391"
- "Show me the publication history for ORCID 0000-0003-1613-5981"
- "What are this author's most cited works?"

## Architecture
```
Claude Desktop → MCP Gateway → OpenAlex MCP Server → OpenAlex API
                      ↓
          Docker Desktop Secrets
          (OPENALEX_EMAIL or
           OPENALEX_API_KEY)
```

## Rate Limits

- **Without email/key**: 1 request/second, 100,000/day
- **With email**: 10 requests/second, 100,000/day
- **With Premium API key**: Higher limits + special filters

Add your email to increase rate limits: Set `OPENALEX_EMAIL` secret

## Development

### Local Testing
```bash
# Set environment variables for testing
export OPENALEX_EMAIL="[email protected]"

# Run directly
python openalex_server.py

# Test MCP protocol
echo '{"jsonrpc":"2.0","method":"tools/list","id":1}' | python openalex_server.py
```

### Adding New Tools

1. Add the function to `openalex_server.py`
2. Decorate with `@mcp.tool()`
3. Use single-line docstrings
4. Update the catalog entry with the new tool name
5. Rebuild the Docker image

## Troubleshooting

### Tools Not Appearing

* Verify Docker image built successfully
* Check catalog and registry files
* Ensure Claude Desktop config includes custom catalog
* Restart Claude Desktop

### API Errors

* Check if OpenAlex API is accessible
* Verify work/author IDs are in correct format
* Ensure rate limits aren't exceeded

### Slow Responses

* Set OPENALEX_EMAIL secret to increase rate limit
* Consider caching frequently accessed data
* Use smaller result limits

## OpenAlex Data

- **240M+ works** indexed from Crossref, PubMed, arXiv, and more
- **100M+ authors** with disambiguated identities
- Free and open access under CC0 license
- No authentication required
- Updated daily with new publications

## Security Considerations

* All secrets stored in Docker Desktop secrets
* Never hardcode credentials
* Running as non-root user
* API requests logged to stderr for debugging
* No sensitive data stored locally

## Additional Resources

- OpenAlex Documentation: https://docs.openalex.org
- OpenAlex Website: https://openalex.org
- API Guide for LLMs: https://docs.openalex.org/api-guide-for-llms
- OpenAlex Premium: https://openalex.org/pricing

## License

MIT License

