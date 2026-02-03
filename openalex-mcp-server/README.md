# OpenAlex MCP Server - Researcher Discovery Edition

A Model Context Protocol server optimized for finding and evaluating academic researchers, perfect for recruiting and competitive intelligence. **Now with GitHub integration!**

## 🚀 Quick Setup

```bash
# 1. Copy files to your machine
cd ~/openalex-mcp-server

# 2. Build the Docker image
docker build -t openalex-mcp-server .

# 3. Test it works
echo '{"jsonrpc": "2.0", "method": "tools/list", "id": 1}' | docker run -i --rm openalex-mcp-server

# 4. Restart Claude Desktop to pick up changes
```

## 🛠️ Available Tools

### Core Tools

| Tool | Description | Example Use |
|------|-------------|-------------|
| `search_works` | Search papers by topic with filters | "Find papers about transformers from 2023" |
| `get_work_details` | Get full details on a paper | "Get abstract and all authors for this paper" |
| `get_work_authors` | List all authors with affiliations | "Who wrote this paper and where do they work?" |
| `search_authors` | Find authors by name | "Find researchers named 'Yann LeCun'" |
| `get_author_details` | Full author profile with h-index | "What's this researcher's publication history?" |
| `get_author_works` | Get an author's publications | "Show me their most cited papers" |

### 🎯 Recruiting-Focused Tools

| Tool | Description | Example Use |
|------|-------------|-------------|
| `find_top_researchers` | Find highly-cited researchers by field/country | "Find top ML researchers in the US at companies" |
| `search_institutions` | Find institutions by name | "Find Google's OpenAlex ID" |
| `get_institution_researchers` | Top researchers at a specific org | "Who are the top researchers at DeepMind?" |
| `find_industry_researchers` | Find researchers at major tech companies | "Who's working on LLMs at Google, OpenAI, Anthropic?" |
| `get_citation_network` | Papers citing or cited by a work | "What papers built on this foundational work?" |
| `batch_author_lookup` | Look up 50 authors in one call | "Get details for all these author IDs" |

### 🐙 GitHub Integration (NEW!)

| Tool | Description | Example Use |
|------|-------------|-------------|
| `search_github_user` | Find GitHub profiles by name | "Find Andrej Karpathy on GitHub" |
| `github_sniff_test` | Analyze a GitHub profile for recruiting | "Analyze @karpathy's GitHub activity" |
| `find_recruitable_researchers` | **🌟 BEST TOOL** - OpenAlex + GitHub combined | "Find LLM researchers in US with active GitHub" |

## 🌟 The Main Event: `find_recruitable_researchers`

This is the tool you want for recruiting. It:

1. Searches OpenAlex for researchers in your topic area
2. Filters by country and h-index (academic credibility)
3. Runs a GitHub "sniff test" on each candidate
4. Returns only researchers who are BOTH academically strong AND active coders

```
find_recruitable_researchers(
    topic="large language models",
    country_code="us",
    min_h_index=15,
    min_github_score=30,
    limit=10
)
```

### GitHub Score Components (0-100)

| Signal | Points | Description |
|--------|--------|-------------|
| Followers 1000+ | 30 | High influence in dev community |
| Followers 100+ | 20 | Good following |
| Followers 10+ | 10 | Some presence |
| 50+ repos | 15 | Very active developer |
| 10+ repos | 10 | Active developer |
| 50+ recent events | 25 | Very active recently |
| 20+ recent events | 20 | Active recently |
| ML/AI in bio | 15 | Self-identifies as ML practitioner |
| ML-related repos | 15 | Has ML projects |
| 1000+ total stars | 20 | Popular projects |
| 100+ total stars | 10 | Some popular projects |
| Marked hireable | 10 | Open to opportunities |

## 🔧 Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `OPENALEX_EMAIL` | Your email for polite pool (10x rate limit) | Recommended |
| `GITHUB_TOKEN` | GitHub Personal Access Token for API | **Required for GitHub tools** |

### Docker MCP Registry Configuration

```yaml
openalex:
  command: docker
  args: ["run", "-i", "--rm", "openalex-mcp-server"]
  env:
    OPENALEX_EMAIL: "your.email@example.com"
    GITHUB_TOKEN: "ghp_your_token_here"
```

### Getting a GitHub Token

1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. Select scopes: `read:user`, `public_repo` (minimum needed)
4. Copy the token and add to your MCP config

## 📊 Filter Options

### Country Codes (ISO 3166-1 alpha-2)
- `us` - United States
- `gb` - United Kingdom
- `cn` - China
- `de` - Germany
- `ca` - Canada
- etc.

### Institution Types
- `company` - For-profit companies (Google, Meta, etc.)
- `education` - Universities and colleges
- `nonprofit` - Non-profit research orgs
- `government` - Government research labs
- `healthcare` - Hospitals, medical centers
- `facility` - Research facilities

### Sort Options
- `cited_by_count:desc` - Most cited first (default)
- `publication_year:desc` - Most recent first
- `works_count:desc` - Most prolific first
- `relevance_score:desc` - Best search match first

## 🐛 Troubleshooting

### "Cannot send a request, as the client has been closed"
The Docker container timed out. Try:
- Reducing `limit` parameter
- Using more specific filters
- Breaking complex queries into multiple simpler ones

### Rate Limiting (403 errors)
- Add your email via `OPENALEX_EMAIL` for 10x higher limits
- Server automatically retries with exponential backoff

### No Results Found
- Try broader search terms
- Relax filter constraints (lower min_h_index, etc.)
- Check if country_code is valid

## 📚 API Reference

Full OpenAlex API documentation: https://docs.openalex.org

LLM-optimized guide: https://docs.openalex.org/api-guide-for-llms
