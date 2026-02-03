#!/usr/bin/env python3
"""
OpenAlex MCP Server - Optimized for Researcher Discovery & Recruiting
======================================================================
A Model Context Protocol server for accessing OpenAlex scholarly data.

Key optimizations based on OpenAlex API best practices:
- Uses per-page=200 for bulk queries (8x fewer API calls)
- Uses select= to limit response fields (faster responses)
- Batch lookups with pipe | syntax (up to 50 IDs per call)
- Proper filtering by country, institution type, h-index
- In-memory caching to reduce redundant calls
- 60-second timeouts with exponential backoff retry
"""

import os
import json
import httpx
import asyncio
from datetime import datetime, timedelta
from functools import lru_cache
from mcp.server.fastmcp import FastMCP

# Initialize the MCP server
mcp = FastMCP("openalex")

# Configuration
BASE_URL = "https://api.openalex.org"
EMAIL = os.environ.get("OPENALEX_EMAIL", "")  # For polite pool (10x rate limit)
TIMEOUT = 60.0  # seconds
MAX_RETRIES = 3
DEFAULT_PER_PAGE = 50  # Balance between speed and response size

# GitHub Configuration
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_API_URL = "https://api.github.com"

# Simple in-memory cache
_cache = {}
CACHE_TTL = timedelta(hours=1)


def _safe_str(value, default="") -> str:
    """Safely convert value to string, handling None."""
    return str(value) if value is not None else default


def _extract_id(url_or_id) -> str:
    """Extract OpenAlex ID from URL or return as-is if already an ID."""
    if url_or_id is None:
        return ""
    s = str(url_or_id)
    return s.replace("https://openalex.org/", "")


def _get_cache(key: str):
    """Get cached value if not expired."""
    if key in _cache:
        value, timestamp = _cache[key]
        if datetime.now() - timestamp < CACHE_TTL:
            return value
        del _cache[key]
    return None


def _set_cache(key: str, value):
    """Set cache value with timestamp."""
    _cache[key] = (value, datetime.now())


def _build_url(endpoint: str, params: dict) -> str:
    """Build URL with mailto parameter for polite pool."""
    if EMAIL:
        params["mailto"] = EMAIL
    
    query_parts = []
    for k, v in params.items():
        if v is not None:
            query_parts.append(f"{k}={v}")
    
    query_string = "&".join(query_parts)
    return f"{BASE_URL}/{endpoint}?{query_string}" if query_string else f"{BASE_URL}/{endpoint}"


async def _fetch_with_retry(url: str) -> dict:
    """Fetch URL with exponential backoff retry."""
    # Check cache first
    cached = _get_cache(url)
    if cached:
        return cached
    
    last_error = None
    
    for attempt in range(MAX_RETRIES):
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.get(url)
                
                if response.status_code == 200:
                    data = response.json()
                    _set_cache(url, data)
                    return data
                elif response.status_code == 403:
                    # Rate limited - wait and retry
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    last_error = f"Rate limited (403). Retried {attempt + 1} times."
                elif response.status_code >= 500:
                    # Server error - wait and retry
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    last_error = f"Server error ({response.status_code}). Retried {attempt + 1} times."
                else:
                    return {"error": f"HTTP {response.status_code}: {response.text[:200]}"}
                    
        except httpx.TimeoutException:
            wait_time = 2 ** attempt
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(wait_time)
            last_error = f"Request timed out after {TIMEOUT}s"
        except Exception as e:
            last_error = str(e)
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(2 ** attempt)
    
    return {"error": f"Failed after {MAX_RETRIES} retries. Last error: {last_error}"}


def _format_author_brief(author: dict) -> str:
    """Format author for brief display."""
    name = author.get("display_name") or "Unknown"
    author_id = _extract_id(author.get("id")) or "N/A"
    
    # Get institution info
    institutions = author.get("last_known_institutions", []) or author.get("last_known_institution", [])
    if isinstance(institutions, dict):
        institutions = [institutions]
    
    inst_str = ""
    if institutions:
        inst = institutions[0]
        inst_name = inst.get("display_name", "")
        country = inst.get("country_code", "")
        inst_type = inst.get("type", "")
        inst_str = f" @ {inst_name}"
        if country:
            inst_str += f" ({country})"
        if inst_type:
            inst_str += f" [{inst_type}]"
    
    # Get metrics
    stats = author.get("summary_stats", {})
    h_index = stats.get("h_index", "N/A")
    works = author.get("works_count", 0)
    citations = author.get("cited_by_count", 0)
    
    orcid = author.get("orcid", "")
    orcid_str = f" | ORCID: {orcid}" if orcid else ""
    
    return f"👤 {name} [{author_id}]{inst_str}\n   📊 h-index: {h_index} | Works: {works} | Citations: {citations:,}{orcid_str}"


def _format_work_brief(work: dict) -> str:
    """Format work for brief display."""
    title = work.get("title") or work.get("display_name") or "Unknown"
    year = work.get("publication_year") or "N/A"
    work_id = _extract_id(work.get("id"))
    citations = work.get("cited_by_count") or 0
    
    # Get authors
    authorships = work.get("authorships", [])[:3]
    author_names = [a.get("author", {}).get("display_name", "Unknown") for a in authorships]
    authors_str = ", ".join(author_names)
    if len(work.get("authorships", [])) > 3:
        authors_str += " et al."
    
    doi = work.get("doi", "")
    doi_str = f"\n   🔗 DOI: {doi}" if doi else ""
    
    return f"📄 {title} ({year})\n   ID: {work_id}\n   👥 {authors_str}\n   📊 {citations:,} citations{doi_str}"


def _format_institution_brief(inst: dict) -> str:
    """Format institution for brief display."""
    name = inst.get("display_name") or "Unknown"
    inst_id = _extract_id(inst.get("id"))
    country = inst.get("country_code") or ""
    inst_type = inst.get("type") or ""
    works = inst.get("works_count") or 0
    citations = inst.get("cited_by_count") or 0
    
    ror = inst.get("ror", "")
    ror_str = f"\n   🔗 ROR: {ror}" if ror else ""
    
    return f"🏫 {name} [{inst_id}]\n   📍 {country} | Type: {inst_type}\n   📊 Works: {works:,} | Citations: {citations:,}{ror_str}"


# =============================================================================
# CORE TOOLS - Works
# =============================================================================

@mcp.tool()
async def search_works(
    query: str,
    limit: int = 10,
    sort: str = "cited_by_count:desc",
    year_from: int = None,
    year_to: int = None,
    country_code: str = None,
    open_access_only: bool = False
) -> str:
    """
    Search for academic works (papers, articles, books) by topic.
    
    Args:
        query: Search terms (searches title, abstract, fulltext)
        limit: Number of results (1-200, default 10)
        sort: Sort order - "cited_by_count:desc", "publication_year:desc", "relevance_score:desc"
        year_from: Filter to works published on or after this year
        year_to: Filter to works published on or before this year
        country_code: Filter by author institution country (e.g., "us", "gb", "cn")
        open_access_only: If True, only return open access works
    
    Returns:
        List of works with titles, authors, citations, and DOIs
    """
    limit = min(max(1, limit), 200)
    
    # Build filters
    filters = []
    if year_from:
        filters.append(f"publication_year:>={year_from}")
    if year_to:
        filters.append(f"publication_year:<={year_to}")
    if country_code:
        filters.append(f"authorships.institutions.country_code:{country_code.lower()}")
    if open_access_only:
        filters.append("is_oa:true")
    
    params = {
        "search": query.replace(" ", "+"),
        "per-page": limit,
        "sort": sort,
        "select": "id,title,display_name,publication_year,authorships,cited_by_count,doi"
    }
    
    if filters:
        params["filter"] = ",".join(filters)
    
    url = _build_url("works", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No works found for '{query}'"
    
    output = [f"✅ Found {len(results)} of {total:,} works for '{query}':\n"]
    for i, work in enumerate(results, 1):
        output.append(f"{i}. {_format_work_brief(work)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def get_work_details(work_id: str) -> str:
    """
    Get detailed information about a specific work.
    
    Args:
        work_id: OpenAlex work ID (e.g., "W2741809807") or DOI
    
    Returns:
        Detailed work information including abstract, all authors, references
    """
    # Handle different ID formats
    if work_id.startswith("http"):
        endpoint = f"works/{work_id}"
    elif work_id.startswith("10."):
        endpoint = f"works/https://doi.org/{work_id}"
    else:
        endpoint = f"works/{work_id}"
    
    url = _build_url(endpoint, {})
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    title = data.get("title", data.get("display_name", "Unknown"))
    year = data.get("publication_year", "N/A")
    work_type = data.get("type", "unknown")
    doi = data.get("doi", "N/A")
    citations = data.get("cited_by_count", 0)
    refs_count = len(data.get("referenced_works", []))
    
    # Authors
    authorships = data.get("authorships", [])
    authors_list = []
    for auth in authorships[:10]:
        author = auth.get("author", {})
        name = author.get("display_name", "Unknown")
        author_id = author.get("id", "").replace("https://openalex.org/", "")
        insts = auth.get("institutions", [])
        inst_names = [i.get("display_name", "") for i in insts[:2]]
        inst_str = f" ({', '.join(inst_names)})" if inst_names else ""
        authors_list.append(f"   • {name} [{author_id}]{inst_str}")
    
    if len(authorships) > 10:
        authors_list.append(f"   ... and {len(authorships) - 10} more authors")
    
    # Topics
    topics = data.get("topics", [])[:5]
    topics_list = [f"   • {t.get('display_name', 'Unknown')} (score: {t.get('score', 0):.2f})" for t in topics]
    
    # Abstract
    abstract = ""
    abstract_index = data.get("abstract_inverted_index", {})
    if abstract_index:
        # Reconstruct abstract from inverted index
        word_positions = []
        for word, positions in abstract_index.items():
            for pos in positions:
                word_positions.append((pos, word))
        word_positions.sort()
        abstract = " ".join(word for _, word in word_positions)[:500]
        if len(abstract) == 500:
            abstract += "..."
    
    output = f"""✅ Work Details:

📄 Title: {title}
📅 Year: {year}
📑 Type: {work_type}
🔗 DOI: {doi}
📊 Cited by: {citations:,} works
📚 References: {refs_count} works

👥 Authors ({len(authorships)}):
{chr(10).join(authors_list)}

💡 Topics:
{chr(10).join(topics_list) if topics_list else '   None identified'}
"""
    
    if abstract:
        output += f"\n📝 Abstract:\n{abstract}"
    
    return output


@mcp.tool()
async def get_work_authors(work_id: str) -> str:
    """
    Get the complete list of authors for a work with their affiliations.
    
    Args:
        work_id: OpenAlex work ID (e.g., "W2741809807")
    
    Returns:
        All authors with their institutions and countries
    """
    if work_id.startswith("http"):
        endpoint = f"works/{work_id}"
    else:
        endpoint = f"works/{work_id}"
    
    params = {"select": "id,title,display_name,authorships"}
    url = _build_url(endpoint, params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    title = data.get("title", data.get("display_name", "Unknown"))
    authorships = data.get("authorships", [])
    
    output = [f"✅ Authors for '{title}':\n"]
    
    for i, auth in enumerate(authorships, 1):
        author = auth.get("author", {})
        name = author.get("display_name", "Unknown")
        author_id = author.get("id", "").replace("https://openalex.org/", "")
        orcid = author.get("orcid", "")
        
        insts = auth.get("institutions", [])
        inst_strs = []
        for inst in insts:
            inst_name = inst.get("display_name", "Unknown")
            country = inst.get("country_code", "")
            inst_strs.append(f"{inst_name} ({country})" if country else inst_name)
        
        orcid_str = f" | ORCID: {orcid}" if orcid else ""
        inst_display = ", ".join(inst_strs) if inst_strs else "No affiliation"
        
        output.append(f"{i}. 👤 {name} [{author_id}]{orcid_str}\n   🏫 {inst_display}\n")
    
    return "\n".join(output)


# =============================================================================
# CORE TOOLS - Authors
# =============================================================================

@mcp.tool()
async def search_authors(
    name: str = "",
    limit: int = 10
) -> str:
    """
    Search for authors by name.
    
    Args:
        name: Author name to search for
        limit: Number of results (1-200, default 10)
    
    Returns:
        List of matching authors with their affiliations and metrics
    """
    limit = min(max(1, limit), 200)
    
    params = {
        "search": name.replace(" ", "+"),
        "per-page": limit,
        "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
    }
    
    url = _build_url("authors", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No authors found matching '{name}'"
    
    output = [f"✅ Found {len(results)} of {total:,} authors matching '{name}':\n"]
    for i, author in enumerate(results, 1):
        output.append(f"{i}. {_format_author_brief(author)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def get_author_details(author_id: str) -> str:
    """
    Get detailed information about an author including metrics and affiliations.
    
    Args:
        author_id: OpenAlex author ID (e.g., "A5023888391") or ORCID
    
    Returns:
        Detailed author profile with h-index, affiliations, and publication history
    """
    if author_id.startswith("http"):
        endpoint = f"authors/{author_id}"
    elif author_id.startswith("0000-"):
        endpoint = f"authors/https://orcid.org/{author_id}"
    else:
        endpoint = f"authors/{author_id}"
    
    url = _build_url(endpoint, {})
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    name = data.get("display_name", "Unknown")
    author_id_clean = data.get("id", "").replace("https://openalex.org/", "")
    orcid = data.get("orcid", "")
    works_count = data.get("works_count", 0)
    citations = data.get("cited_by_count", 0)
    
    # Summary stats
    stats = data.get("summary_stats", {})
    h_index = stats.get("h_index", "N/A")
    i10_index = stats.get("i10_index", "N/A")
    mean_citedness = stats.get("2yr_mean_citedness", "N/A")
    if isinstance(mean_citedness, float):
        mean_citedness = f"{mean_citedness:.2f}"
    
    # Current affiliations
    current_insts = data.get("last_known_institutions", [])
    if isinstance(current_insts, dict):
        current_insts = [current_insts]
    
    current_list = []
    for inst in current_insts:
        inst_name = inst.get("display_name", "Unknown")
        country = inst.get("country_code", "")
        inst_type = inst.get("type", "")
        inst_id = inst.get("id", "").replace("https://openalex.org/", "")
        current_list.append(f"   • {inst_name} ({country}) [{inst_type}] - {inst_id}")
    
    # Affiliation history
    affiliations = data.get("affiliations", [])[:8]
    history_list = []
    for aff in affiliations:
        inst = aff.get("institution", {})
        years = aff.get("years", [])
        inst_name = inst.get("display_name", "Unknown")
        year_range = f"{min(years)}-{max(years)}" if years else "N/A"
        history_list.append(f"   • {inst_name} ({year_range})")
    
    # Recent activity
    counts_by_year = data.get("counts_by_year", [])[:5]
    activity_list = []
    for year_data in counts_by_year:
        year = year_data.get("year", "N/A")
        year_works = year_data.get("works_count", 0)
        year_cites = year_data.get("cited_by_count", 0)
        activity_list.append(f"   • {year}: {year_works} works, {year_cites:,} citations")
    
    orcid_str = f"\n🔗 ORCID: {orcid}" if orcid else ""
    
    output = f"""✅ Author Details:

👤 Name: {name}
🆔 ID: {author_id_clean}{orcid_str}
📊 Total Works: {works_count:,}
📈 Total Citations: {citations:,}

📊 Metrics:
   • h-index: {h_index}
   • i10-index: {i10_index}
   • 2yr Mean Citedness: {mean_citedness}

🏫 Current Affiliation(s):
{chr(10).join(current_list) if current_list else '   Unknown'}

📚 Affiliation History:
{chr(10).join(history_list) if history_list else '   None available'}

📊 Recent Activity:
{chr(10).join(activity_list) if activity_list else '   None available'}
"""
    
    return output


@mcp.tool()
async def get_author_works(
    author_id: str,
    limit: int = 10,
    sort: str = "cited_by_count:desc"
) -> str:
    """
    Get works by a specific author.
    
    Args:
        author_id: OpenAlex author ID (e.g., "A5023888391")
        limit: Number of works to return (1-50, default 10)
        sort: Sort order - "cited_by_count:desc", "publication_year:desc"
    
    Returns:
        List of the author's works sorted by specified criteria
    """
    limit = min(max(1, limit), 50)
    
    # Clean author ID
    if author_id.startswith("https://openalex.org/"):
        author_id = author_id.replace("https://openalex.org/", "")
    
    params = {
        "filter": f"authorships.author.id:{author_id}",
        "per-page": limit,
        "sort": sort,
        "select": "id,title,display_name,publication_year,cited_by_count,doi,authorships"
    }
    
    url = _build_url("works", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No works found for author {author_id}"
    
    output = [f"✅ Found {len(results)} of {total:,} works by author {author_id}:\n"]
    for i, work in enumerate(results, 1):
        output.append(f"{i}. {_format_work_brief(work)}\n")
    
    return "\n".join(output)


# =============================================================================
# NEW RECRUITING-FOCUSED TOOLS
# =============================================================================

@mcp.tool()
async def find_top_researchers(
    topic: str,
    country_code: str = "us",
    institution_type: str = None,
    min_h_index: int = 10,
    min_citations: int = 1000,
    limit: int = 20
) -> str:
    """
    Find top researchers in a field, filtered by location and institution type.
    IDEAL FOR RECRUITING - finds highly qualified candidates.
    
    Args:
        topic: Research area (e.g., "machine learning", "computer vision", "NLP")
        country_code: Country filter (e.g., "us", "gb", "cn", "de"). Use "us" for United States.
        institution_type: Filter by type - "company", "education", "nonprofit", "government", or None for all
        min_h_index: Minimum h-index (default 10, use 20+ for senior researchers)
        min_citations: Minimum total citations (default 1000)
        limit: Number of results (1-100, default 20)
    
    Returns:
        Ranked list of researchers with their institutions, h-index, and citations
    """
    limit = min(max(1, limit), 100)
    
    # First, search works in the topic to find active authors
    work_params = {
        "search": topic.replace(" ", "+"),
        "filter": f"authorships.institutions.country_code:{country_code.lower()},publication_year:>2020",
        "per-page": 200,
        "sort": "cited_by_count:desc",
        "select": "authorships"
    }
    
    if institution_type:
        work_params["filter"] += f",authorships.institutions.type:{institution_type}"
    
    url = _build_url("works", work_params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    # Extract unique author IDs from top works
    author_ids = set()
    for work in data.get("results", []):
        for authorship in work.get("authorships", []):
            author = authorship.get("author") or {}
            author_id = _extract_id(author.get("id"))
            if author_id:
                author_ids.add(author_id)
            if len(author_ids) >= 100:  # Limit to avoid too many lookups
                break
        if len(author_ids) >= 100:
            break
    
    if not author_ids:
        return f"No researchers found for '{topic}' in {country_code.upper()}"
    
    # Build filters for author search
    filters = [
        f"affiliations.institution.country_code:{country_code.lower()}",
        f"summary_stats.h_index:>{min_h_index - 1}",
        f"cited_by_count:>{min_citations - 1}"
    ]
    
    if institution_type:
        filters.append(f"affiliations.institution.type:{institution_type}")
    
    # Batch lookup authors (up to 50 at a time)
    author_id_list = list(author_ids)[:50]
    author_filter = "|".join(author_id_list)
    
    author_params = {
        "filter": f"id:{author_filter}," + ",".join(filters),
        "per-page": limit,
        "sort": "cited_by_count:desc",
        "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
    }
    
    url = _build_url("authors", author_params)
    author_data = await _fetch_with_retry(url)
    
    if "error" in author_data:
        # Fallback: direct author search without batch filter
        author_params = {
            "filter": ",".join(filters),
            "per-page": limit,
            "sort": "cited_by_count:desc",
            "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
        }
        url = _build_url("authors", author_params)
        author_data = await _fetch_with_retry(url)
    
    if "error" in author_data:
        return f"❌ Error: {author_data['error']}"
    
    results = author_data.get("results", [])
    total = author_data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No researchers found matching criteria in '{topic}' ({country_code.upper()})"
    
    type_str = f" at {institution_type} institutions" if institution_type else ""
    output = [f"✅ Top {len(results)} researchers in '{topic}' ({country_code.upper()}){type_str}:\n"]
    output.append(f"   Filters: h-index > {min_h_index}, citations > {min_citations:,}\n")
    
    for i, author in enumerate(results, 1):
        output.append(f"{i}. {_format_author_brief(author)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def search_institutions(
    query: str,
    country_code: str = None,
    institution_type: str = None,
    limit: int = 10
) -> str:
    """
    Search for institutions (universities, companies, research labs).
    
    Args:
        query: Search term (e.g., "Google", "MIT", "Stanford")
        country_code: Filter by country (e.g., "us", "gb")
        institution_type: Filter by type - "company", "education", "nonprofit", "government", "healthcare", "facility"
        limit: Number of results (1-50, default 10)
    
    Returns:
        List of institutions with IDs (useful for further filtering)
    """
    limit = min(max(1, limit), 50)
    
    filters = []
    if country_code:
        filters.append(f"country_code:{country_code.lower()}")
    if institution_type:
        filters.append(f"type:{institution_type}")
    
    params = {
        "search": query.replace(" ", "+"),
        "per-page": limit,
        "select": "id,display_name,country_code,type,works_count,cited_by_count,ror"
    }
    
    if filters:
        params["filter"] = ",".join(filters)
    
    url = _build_url("institutions", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No institutions found for '{query}'"
    
    output = [f"✅ Found {len(results)} of {total:,} institutions matching '{query}':\n"]
    for i, inst in enumerate(results, 1):
        output.append(f"{i}. {_format_institution_brief(inst)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def get_institution_researchers(
    institution_id: str,
    min_h_index: int = 10,
    limit: int = 20,
    sort: str = "cited_by_count:desc"
) -> str:
    """
    Get top researchers at a specific institution.
    USEFUL FOR RECRUITING - see who works at a target company/university.
    
    Args:
        institution_id: OpenAlex institution ID (e.g., "I136199984" for MIT)
        min_h_index: Minimum h-index filter (default 10)
        limit: Number of results (1-100, default 20)
        sort: Sort by "cited_by_count:desc" or "works_count:desc"
    
    Returns:
        Top researchers at the institution with their metrics
    """
    limit = min(max(1, limit), 100)
    
    # Clean institution ID
    if institution_id.startswith("https://openalex.org/"):
        institution_id = institution_id.replace("https://openalex.org/", "")
    
    params = {
        "filter": f"affiliations.institution.id:{institution_id},summary_stats.h_index:>{min_h_index - 1}",
        "per-page": limit,
        "sort": sort,
        "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
    }
    
    url = _build_url("authors", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No researchers found at institution {institution_id} with h-index > {min_h_index}"
    
    output = [f"✅ Top {len(results)} of {total:,} researchers at {institution_id}:\n"]
    output.append(f"   Filter: h-index > {min_h_index}\n")
    
    for i, author in enumerate(results, 1):
        output.append(f"{i}. {_format_author_brief(author)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def find_industry_researchers(
    topic: str,
    companies: str = "Google,Microsoft,Meta,Amazon,Apple,OpenAI,Anthropic,DeepMind",
    min_h_index: int = 15,
    limit: int = 30
) -> str:
    """
    Find researchers at top tech companies working in a specific area.
    IDEAL FOR COMPETITIVE INTELLIGENCE - see who's working on what at major companies.
    
    Args:
        topic: Research area (e.g., "large language models", "reinforcement learning")
        companies: Comma-separated company names to search (default: major tech companies)
        min_h_index: Minimum h-index (default 15 for senior researchers)
        limit: Total results across all companies (default 30)
    
    Returns:
        Researchers at specified companies working in the topic area
    """
    company_list = [c.strip() for c in companies.split(",")]
    all_researchers = []
    
    for company in company_list[:8]:  # Limit to 8 companies to avoid timeout
        # First find the institution ID
        inst_params = {
            "search": company.replace(" ", "+"),
            "filter": "type:company",
            "per-page": 1,
            "select": "id,display_name"
        }
        
        url = _build_url("institutions", inst_params)
        inst_data = await _fetch_with_retry(url)
        
        if "error" in inst_data or not inst_data.get("results"):
            continue
        
        inst = inst_data["results"][0]
        inst_id = inst["id"].replace("https://openalex.org/", "")
        inst_name = inst["display_name"]
        
        # Search for works in topic by this institution
        work_params = {
            "search": topic.replace(" ", "+"),
            "filter": f"authorships.institutions.id:{inst_id},publication_year:>2021",
            "per-page": 50,
            "sort": "cited_by_count:desc",
            "select": "authorships"
        }
        
        url = _build_url("works", work_params)
        work_data = await _fetch_with_retry(url)
        
        if "error" in work_data:
            continue
        
        # Extract author IDs
        seen_authors = set()
        for work in work_data.get("results", []):
            for authorship in work.get("authorships", []):
                # Check if author is at this institution
                author_insts = [_extract_id(i.get("id")) 
                               for i in (authorship.get("institutions") or [])]
                if inst_id in author_insts:
                    author = authorship.get("author") or {}
                    author_id = _extract_id(author.get("id"))
                    if author_id and author_id not in seen_authors:
                        seen_authors.add(author_id)
                        all_researchers.append({
                            "author_id": author_id,
                            "author_name": author.get("display_name") or "Unknown",
                            "company": inst_name
                        })
    
    if not all_researchers:
        return f"No researchers found at specified companies working on '{topic}'"
    
    # Batch lookup author details
    author_ids = [r["author_id"] for r in all_researchers[:50]]
    
    if len(author_ids) > 50:
        author_ids = author_ids[:50]
    
    author_filter = "|".join(author_ids)
    
    params = {
        "filter": f"id:{author_filter},summary_stats.h_index:>{min_h_index - 1}",
        "per-page": limit,
        "sort": "cited_by_count:desc",
        "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
    }
    
    url = _build_url("authors", params)
    author_data = await _fetch_with_retry(url)
    
    if "error" in author_data:
        return f"❌ Error fetching author details: {author_data['error']}"
    
    results = author_data.get("results", [])
    
    if not results:
        return f"No researchers with h-index > {min_h_index} found at specified companies for '{topic}'"
    
    output = [f"✅ Found {len(results)} researchers at tech companies working on '{topic}':\n"]
    output.append(f"   Companies searched: {', '.join(company_list[:8])}\n")
    output.append(f"   Filter: h-index > {min_h_index}\n")
    
    for i, author in enumerate(results, 1):
        output.append(f"{i}. {_format_author_brief(author)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def get_citation_network(
    work_id: str,
    direction: str = "citing",
    limit: int = 20
) -> str:
    """
    Get papers that cite this work OR papers this work references.
    
    Args:
        work_id: OpenAlex work ID (e.g., "W2741809807")
        direction: "citing" for papers that cite this work, "referenced" for papers this work cites
        limit: Number of results (1-50, default 20)
    
    Returns:
        List of related works in the citation network
    """
    limit = min(max(1, limit), 50)
    
    # Clean work ID
    if work_id.startswith("https://openalex.org/"):
        work_id = work_id.replace("https://openalex.org/", "")
    
    if direction == "citing":
        # Get works that cite this work
        params = {
            "filter": f"cites:{work_id}",
            "per-page": limit,
            "sort": "cited_by_count:desc",
            "select": "id,title,display_name,publication_year,cited_by_count,doi,authorships"
        }
    else:
        # Get the work's references
        # First, get the work to find its referenced_works
        url = _build_url(f"works/{work_id}", {"select": "id,title,referenced_works"})
        data = await _fetch_with_retry(url)
        
        if "error" in data:
            return f"❌ Error: {data['error']}"
        
        refs = data.get("referenced_works", [])[:limit]
        if not refs:
            return f"No referenced works found for {work_id}"
        
        # Batch lookup the referenced works
        ref_ids = [r.replace("https://openalex.org/", "") for r in refs]
        ref_filter = "|".join(ref_ids)
        
        params = {
            "filter": f"id:{ref_filter}",
            "per-page": limit,
            "sort": "cited_by_count:desc",
            "select": "id,title,display_name,publication_year,cited_by_count,doi,authorships"
        }
    
    url = _build_url("works", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    total = data.get("meta", {}).get("count", 0)
    
    if not results:
        return f"No {direction} works found for {work_id}"
    
    direction_label = "citing" if direction == "citing" else "referenced by"
    output = [f"✅ Works {direction_label} {work_id} ({len(results)} of {total:,}):\n"]
    
    for i, work in enumerate(results, 1):
        output.append(f"{i}. {_format_work_brief(work)}\n")
    
    return "\n".join(output)


@mcp.tool()
async def batch_author_lookup(author_ids: str) -> str:
    """
    Look up multiple authors at once (up to 50).
    EFFICIENT - single API call for multiple authors.
    
    Args:
        author_ids: Comma or pipe-separated author IDs (e.g., "A5023888391,A5027001025")
    
    Returns:
        Details for all requested authors
    """
    # Parse author IDs
    ids = [id.strip().replace("https://openalex.org/", "") 
           for id in author_ids.replace("|", ",").split(",") 
           if id.strip()]
    
    if not ids:
        return "❌ No valid author IDs provided"
    
    if len(ids) > 50:
        ids = ids[:50]
    
    id_filter = "|".join(ids)
    
    params = {
        "filter": f"id:{id_filter}",
        "per-page": 50,
        "select": "id,display_name,last_known_institutions,summary_stats,works_count,cited_by_count,orcid"
    }
    
    url = _build_url("authors", params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ Error: {data['error']}"
    
    results = data.get("results", [])
    
    if not results:
        return "No authors found for the provided IDs"
    
    output = [f"✅ Found {len(results)} authors:\n"]
    for i, author in enumerate(results, 1):
        output.append(f"{i}. {_format_author_brief(author)}\n")
    
    return "\n".join(output)


# =============================================================================
# GITHUB INTEGRATION
# =============================================================================

async def _github_fetch(endpoint: str, params: dict = None) -> dict:
    """Fetch from GitHub API with authentication."""
    if not GITHUB_TOKEN:
        return {"error": "GITHUB_TOKEN not configured"}
    
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "OpenAlex-MCP-Server"
    }
    
    url = f"{GITHUB_API_URL}/{endpoint}"
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=headers, params=params)
            
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 404:
                return {"error": "not_found"}
            elif response.status_code == 403:
                return {"error": "rate_limited"}
            else:
                return {"error": f"HTTP {response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


def _normalize_name_for_search(name: str) -> list:
    """Generate search variations for a name."""
    if not name:
        return []
    
    # Clean the name
    name = name.strip()
    
    # Generate variations
    variations = []
    
    # Full name as-is (lowercase, no spaces for username guess)
    variations.append(name.lower().replace(" ", ""))
    variations.append(name.lower().replace(" ", "-"))
    variations.append(name.lower().replace(" ", "_"))
    
    # First + Last initial
    parts = name.split()
    if len(parts) >= 2:
        first = parts[0].lower()
        last = parts[-1].lower()
        variations.append(f"{first}{last}")
        variations.append(f"{first}-{last}")
        variations.append(f"{first}_{last}")
        variations.append(f"{first[0]}{last}")
        variations.append(f"{first}{last[0]}")
        variations.append(last)  # Just last name
    
    return list(set(variations))[:5]  # Dedupe and limit


def _calculate_github_score(user_data: dict, events: list, repos: list) -> dict:
    """Calculate a recruitability score based on GitHub activity."""
    score = 0
    signals = []
    
    # Basic profile signals
    followers = user_data.get("followers", 0)
    public_repos = user_data.get("public_repos", 0)
    
    if followers >= 1000:
        score += 30
        signals.append(f"🌟 High influence ({followers:,} followers)")
    elif followers >= 100:
        score += 20
        signals.append(f"⭐ Good following ({followers:,} followers)")
    elif followers >= 10:
        score += 10
        signals.append(f"👥 Some followers ({followers})")
    
    if public_repos >= 50:
        score += 15
        signals.append(f"📦 Very active ({public_repos} repos)")
    elif public_repos >= 10:
        score += 10
        signals.append(f"📦 Active ({public_repos} repos)")
    
    # Recent activity (events in last 90 days)
    recent_events = len(events) if events else 0
    if recent_events >= 50:
        score += 25
        signals.append(f"🔥 Very active recently ({recent_events} events)")
    elif recent_events >= 20:
        score += 20
        signals.append(f"✅ Active recently ({recent_events} events)")
    elif recent_events >= 5:
        score += 10
        signals.append(f"📊 Some recent activity ({recent_events} events)")
    elif recent_events == 0:
        signals.append("⚠️ No recent public activity")
    
    # Check for ML/AI related repos or bio
    bio = (user_data.get("bio") or "").lower()
    ml_keywords = ["machine learning", "deep learning", "ml", "ai", "neural", "nlp", 
                   "computer vision", "pytorch", "tensorflow", "llm", "transformer"]
    
    bio_matches = [kw for kw in ml_keywords if kw in bio]
    if bio_matches:
        score += 15
        signals.append(f"🤖 ML/AI in bio: {', '.join(bio_matches[:3])}")
    
    # Check repos for ML content
    ml_repos = []
    total_stars = 0
    for repo in (repos or [])[:30]:
        total_stars += repo.get("stargazers_count", 0)
        desc = (repo.get("description") or "").lower()
        name = (repo.get("name") or "").lower()
        lang = (repo.get("language") or "").lower()
        
        if any(kw in desc or kw in name for kw in ml_keywords) or lang == "jupyter notebook":
            ml_repos.append(repo.get("name"))
    
    if ml_repos:
        score += 15
        signals.append(f"🧠 ML repos: {', '.join(ml_repos[:3])}")
    
    if total_stars >= 1000:
        score += 20
        signals.append(f"⭐ {total_stars:,} total stars")
    elif total_stars >= 100:
        score += 10
        signals.append(f"⭐ {total_stars} total stars")
    
    # Location/hireable signals
    if user_data.get("hireable"):
        score += 10
        signals.append("✅ Marked as hireable")
    
    location = user_data.get("location", "")
    if location:
        signals.append(f"📍 {location}")
    
    company = user_data.get("company", "")
    if company:
        signals.append(f"🏢 {company}")
    
    return {
        "score": min(score, 100),  # Cap at 100
        "signals": signals,
        "username": user_data.get("login"),
        "url": user_data.get("html_url"),
        "followers": followers,
        "public_repos": public_repos,
        "recent_events": recent_events
    }


@mcp.tool()
async def search_github_user(name: str) -> str:
    """
    Search for a GitHub user by name.
    
    Args:
        name: Person's name to search for
    
    Returns:
        Matching GitHub profiles with activity metrics
    """
    if not GITHUB_TOKEN:
        return "❌ GITHUB_TOKEN not configured. Add it to your MCP server environment."
    
    # Search GitHub users
    params = {
        "q": f"{name} type:user",
        "per_page": 5
    }
    
    result = await _github_fetch("search/users", params)
    
    if "error" in result:
        return f"❌ GitHub API error: {result['error']}"
    
    users = result.get("items", [])
    if not users:
        return f"No GitHub users found matching '{name}'"
    
    output = [f"✅ Found {len(users)} GitHub users matching '{name}':\n"]
    
    for i, user in enumerate(users, 1):
        login = user.get("login", "unknown")
        url = user.get("html_url", "")
        
        # Get detailed user info
        user_detail = await _github_fetch(f"users/{login}")
        if "error" not in user_detail:
            followers = user_detail.get("followers", 0)
            repos = user_detail.get("public_repos", 0)
            bio = user_detail.get("bio", "")
            location = user_detail.get("location", "")
            company = user_detail.get("company", "")
            
            output.append(f"{i}. 👤 {login}")
            output.append(f"   🔗 {url}")
            if bio:
                output.append(f"   📝 {bio[:100]}{'...' if len(bio or '') > 100 else ''}")
            output.append(f"   👥 {followers:,} followers | 📦 {repos} repos")
            if location:
                output.append(f"   📍 {location}")
            if company:
                output.append(f"   🏢 {company}")
            output.append("")
        else:
            output.append(f"{i}. 👤 {login} - {url}\n")
    
    return "\n".join(output)


@mcp.tool()
async def github_sniff_test(username: str) -> str:
    """
    Perform a detailed GitHub activity analysis for recruiting purposes.
    
    Args:
        username: GitHub username to analyze
    
    Returns:
        Detailed activity report with recruitability score
    """
    if not GITHUB_TOKEN:
        return "❌ GITHUB_TOKEN not configured. Add it to your MCP server environment."
    
    # Get user profile
    user_data = await _github_fetch(f"users/{username}")
    if "error" in user_data:
        if user_data["error"] == "not_found":
            return f"❌ GitHub user '{username}' not found"
        return f"❌ GitHub API error: {user_data['error']}"
    
    # Get recent events (activity)
    events = await _github_fetch(f"users/{username}/events/public", {"per_page": 100})
    if "error" in events:
        events = []
    
    # Get repos
    repos = await _github_fetch(f"users/{username}/repos", {"per_page": 100, "sort": "updated"})
    if "error" in repos:
        repos = []
    
    # Calculate score
    analysis = _calculate_github_score(user_data, events, repos)
    
    # Format output
    output = [f"✅ GitHub Analysis for @{username}\n"]
    output.append(f"🎯 Recruitability Score: {analysis['score']}/100\n")
    output.append(f"🔗 {analysis['url']}\n")
    output.append("\n📊 Signals:")
    for signal in analysis["signals"]:
        output.append(f"   {signal}")
    
    # Top repos
    if repos:
        output.append("\n📦 Top Repos:")
        sorted_repos = sorted(repos, key=lambda x: x.get("stargazers_count", 0), reverse=True)[:5]
        for repo in sorted_repos:
            name = repo.get("name", "")
            stars = repo.get("stargazers_count", 0)
            lang = repo.get("language", "")
            desc = (repo.get("description") or "")[:60]
            output.append(f"   ⭐ {stars:,} | {name} ({lang}) - {desc}")
    
    return "\n".join(output)


@mcp.tool()
async def find_recruitable_researchers(
    topic: str,
    country_code: str = "us",
    min_h_index: int = 15,
    min_github_score: int = 30,
    limit: int = 10
) -> str:
    """
    Find researchers who are both academically strong AND active on GitHub.
    BEST TOOL FOR RECRUITING - combines OpenAlex + GitHub signals.
    
    Args:
        topic: Research area (e.g., "large language models", "computer vision")
        country_code: Country filter (e.g., "us", "gb")
        min_h_index: Minimum h-index from OpenAlex (default 15)
        min_github_score: Minimum GitHub recruitability score 0-100 (default 30)
        limit: Max results to return (default 10)
    
    Returns:
        Researchers ranked by combined academic + GitHub signals
    """
    if not GITHUB_TOKEN:
        return "❌ GITHUB_TOKEN not configured. Add it to your MCP server environment."
    
    output = [f"🔍 Searching for recruitable researchers in '{topic}' ({country_code.upper()})...\n"]
    
    # Step 1: Find candidate researchers via OpenAlex
    work_params = {
        "search": topic.replace(" ", "+"),
        "filter": f"authorships.institutions.country_code:{country_code.lower()},publication_year:>2021",
        "per-page": 100,
        "sort": "cited_by_count:desc",
        "select": "authorships"
    }
    
    url = _build_url("works", work_params)
    data = await _fetch_with_retry(url)
    
    if "error" in data:
        return f"❌ OpenAlex error: {data['error']}"
    
    # Extract unique authors
    candidates = {}
    for work in data.get("results", []):
        for authorship in work.get("authorships", []):
            author = authorship.get("author") or {}
            author_id = _extract_id(author.get("id"))
            if author_id and author_id not in candidates:
                candidates[author_id] = {
                    "name": author.get("display_name") or "Unknown",
                    "id": author_id
                }
            if len(candidates) >= 50:
                break
        if len(candidates) >= 50:
            break
    
    if not candidates:
        return f"No researchers found for '{topic}' in {country_code.upper()}"
    
    output.append(f"📚 Found {len(candidates)} candidate researchers from OpenAlex\n")
    
    # Step 2: Get author details and filter by h-index
    author_ids = list(candidates.keys())[:50]
    author_filter = "|".join(author_ids)
    
    author_params = {
        "filter": f"id:{author_filter},summary_stats.h_index:>{min_h_index - 1}",
        "per-page": 50,
        "sort": "cited_by_count:desc",
        "select": "id,display_name,summary_stats,works_count,cited_by_count,orcid,last_known_institutions"
    }
    
    url = _build_url("authors", author_params)
    author_data = await _fetch_with_retry(url)
    
    if "error" in author_data:
        return f"❌ OpenAlex author lookup error: {author_data['error']}"
    
    qualified_authors = author_data.get("results", [])
    
    if not qualified_authors:
        return f"No researchers with h-index > {min_h_index} found for '{topic}'"
    
    output.append(f"🎓 {len(qualified_authors)} researchers pass h-index filter (>{min_h_index})\n")
    output.append("🔎 Running GitHub sniff test...\n")
    
    # Step 3: GitHub sniff test for each candidate
    recruitable = []
    
    for author in qualified_authors[:20]:  # Limit GitHub lookups to avoid rate limits
        name = author.get("display_name") or "Unknown"
        author_id = _extract_id(author.get("id"))
        h_index = (author.get("summary_stats") or {}).get("h_index", 0)
        citations = author.get("cited_by_count", 0)
        
        # Get institution
        insts = author.get("last_known_institutions") or []
        inst_name = insts[0].get("display_name", "") if insts else ""
        
        # Search GitHub
        search_result = await _github_fetch("search/users", {"q": f"{name} type:user", "per_page": 3})
        
        if "error" in search_result or not search_result.get("items"):
            continue
        
        # Check top matches
        best_github = None
        best_score = 0
        
        for gh_user in search_result.get("items", [])[:3]:
            login = gh_user.get("login", "")
            
            # Get detailed info
            user_detail = await _github_fetch(f"users/{login}")
            if "error" in user_detail:
                continue
            
            events = await _github_fetch(f"users/{login}/events/public", {"per_page": 50})
            repos = await _github_fetch(f"users/{login}/repos", {"per_page": 30, "sort": "updated"})
            
            if "error" in events:
                events = []
            if "error" in repos:
                repos = []
            
            analysis = _calculate_github_score(user_detail, events, repos)
            
            if analysis["score"] > best_score:
                best_score = analysis["score"]
                best_github = {
                    "username": login,
                    "url": user_detail.get("html_url", ""),
                    "score": analysis["score"],
                    "signals": analysis["signals"][:4],  # Top 4 signals
                    "followers": analysis["followers"]
                }
        
        if best_github and best_github["score"] >= min_github_score:
            recruitable.append({
                "name": name,
                "author_id": author_id,
                "h_index": h_index,
                "citations": citations,
                "institution": inst_name,
                "github": best_github
            })
        
        if len(recruitable) >= limit:
            break
    
    if not recruitable:
        return f"No researchers found with both h-index > {min_h_index} AND GitHub score > {min_github_score}"
    
    # Format results
    output.append(f"✅ Found {len(recruitable)} recruitable researchers:\n")
    output.append("=" * 60 + "\n")
    
    for i, r in enumerate(recruitable, 1):
        gh = r["github"]
        output.append(f"{i}. 👤 {r['name']}")
        output.append(f"   🎓 h-index: {r['h_index']} | Citations: {r['citations']:,}")
        if r["institution"]:
            output.append(f"   🏢 {r['institution']}")
        output.append(f"   🐙 GitHub: @{gh['username']} (Score: {gh['score']}/100)")
        output.append(f"      {gh['url']}")
        output.append(f"      👥 {gh['followers']:,} followers")
        for signal in gh["signals"]:
            output.append(f"      {signal}")
        output.append("")
    
    return "\n".join(output)


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    mcp.run(transport="stdio")
