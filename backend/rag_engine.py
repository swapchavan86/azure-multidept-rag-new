from anthropic import Anthropic
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from azure.core.credentials import AzureKeyCredential
from google import genai
from google.genai import types
import json

from backend.config import settings
from backend.departments import (
    build_department_filter,
    normalize_department,
    validate_target_departments,
)

anthropic_client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)


def classify_query_intent(query: str, current_filter: str) -> dict:
    current_filter = normalize_department(current_filter, allow_all=True)
    if current_filter != "All":
        return {"target_departments": [current_filter], "is_ambiguous": False}

    router_prompt = f"""You are an enterprise query classifier.
Departments available: ['IT', 'Health', 'HR', 'Finance'].
User Query: "{query}"

Analyze whether the query strictly targets one department or is ambiguous/cross-departmental across organizational functions (e.g., 'virus' relates to both IT security and Health policy; 'remote work' spans HR and IT security).

Respond ONLY with valid JSON in this exact structure:
{{"target_departments": ["IT", "Health"], "is_ambiguous": true, "reason": "Mentions virus"}}"""

    msg = anthropic_client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=150,
        messages=[{"role": "user", "content": router_prompt}]
    )
    raw_text = extract_claude_text(msg)
    try:
        classification = json.loads(raw_text)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Department classifier returned invalid JSON; retrieval was stopped.") from exc

    if not isinstance(classification, dict):
        raise ValueError("Department classifier returned an invalid response; retrieval was stopped.")
    departments = validate_target_departments(classification.get("target_departments"))
    ambiguous = classification.get("is_ambiguous")
    if not isinstance(ambiguous, bool):
        raise ValueError("Department classifier returned an invalid ambiguity flag.")
    classification["target_departments"] = departments
    classification["is_ambiguous"] = ambiguous
    return classification


def extract_claude_text(response) -> str:
    text_parts = [
        block.text
        for block in response.content
        if getattr(block, "type", None) == "text" and hasattr(block, "text")
    ]
    return "\n".join(text_parts).strip()


def execute_hybrid_search(query: str, target_departments: list, top_k: int = 6):
    emb_resp = gemini_client.models.embed_content(
        model="gemini-embedding-001",
        contents=query,
        config=types.EmbedContentConfig(output_dimensionality=768),
    )
    query_vector = emb_resp.embeddings[0].values
    vector_query = VectorizedQuery(
        vector=query_vector, k_nearest_neighbors=top_k, fields="content_vector"
    )

    search_client = SearchClient(
        endpoint=settings.AZURE_SEARCH_ENDPOINT,
        index_name=settings.AZURE_SEARCH_INDEX_NAME,
        credential=AzureKeyCredential(settings.AZURE_SEARCH_ADMIN_KEY)
    )

    # Empty or unknown scopes are rejected; they must never become an unfiltered search.
    filter_expr = build_department_filter(target_departments)

    results = search_client.search(
        search_text=query,
        vector_queries=[vector_query],
        filter=filter_expr,
        query_type="semantic",
        semantic_configuration_name="dept-semantic-config",
        top=top_k,
        select=[
            "id", "content", "department", "source_file", "page_number",
            "document_version", "content_hash"
        ]
    )
    return list(results)


def generate_grounded_response(query: str, retrieved_docs: list, classification: dict) -> str:
    if not retrieved_docs:
        return "I cannot find this information in the uploaded knowledge base."

    context_blocks = []
    for doc in retrieved_docs:
        context_blocks.append(
            f"--- CHUNK ID: {doc['id']} | DEPT: {doc['department']} | FILE: {doc['source_file']} "
            f"| VERSION: {doc.get('document_version', 'legacy')} | PAGE: {doc['page_number']} ---\n"
            f"{doc['content']}\n"
        )
    formatted_context = "\n".join(context_blocks)

    system_prompt = """You are an enterprise assistant. Answer strictly and solely using the provided context blocks.
Rules:
1. If the context contains multiple departments for an ambiguous topic, explicitly structure your answer with separate departmental sections (e.g., '### IT Department Policy', '### Health & Safety SOP').
2. Every factual claim or directive must include an inline citation citing the exact chunk metadata format: [Source: filename | Page: X | ChunkID: Y].
3. Never use external knowledge or make assumptions.
4. If the context does not contain enough information to answer the question, state: 'I cannot find this information in the uploaded knowledge base.'"""

    user_message = f"""Context:
{formatted_context}

User Query: {query}"""

    response = anthropic_client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=2500,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}]
    )
    return extract_claude_text(response)
