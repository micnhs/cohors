"""Create Azure AI Search indexes + Foundry IQ knowledge sources / knowledge bases for the PMS pilot.

Idempotent (PUT create-or-update). Auth: Entra ID (DefaultAzureCredential) – the caller needs
'Search Service Contributor' (granted to the deploying principal by Bicep).

Env (azd outputs): AZURE_SEARCH_ENDPOINT, AZURE_OPENAI_ENDPOINT, AZURE_AI_EMBEDDING_DEPLOYMENT (optional)
Optional seed data: JSONL files ./samples/knowledge/<index-name>.jsonl (one document per line, without vectors;
the integrated vectorizer is used at query time, document vectors are computed here if SEED_EMBED=true).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests
from azure.identity import DefaultAzureCredential

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "infra" / "search" / "pms-search.json"
SEARCH_SCOPE = "https://search.azure.com/.default"
COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if not value:
        sys.exit(f"missing environment variable {name}")
    return value


def build_index(spec: dict, cfg: dict, aoai_endpoint: str, embedding: str) -> dict:
    fields = [dict(f) for f in cfg["commonFields"]] + [dict(f) for f in spec.get("extraFields", [])]
    return {
        "name": spec["name"],
        "description": spec.get("description"),
        "fields": fields,
        "vectorSearch": {
            "algorithms": [{"name": "pms-hnsw", "kind": "hnsw", "hnswParameters": {"metric": "cosine"}}],
            "vectorizers": [
                {
                    "name": "pms-aoai-vectorizer",
                    "kind": "azureOpenAI",
                    # no apiKey -> the search service's system-assigned identity is used
                    "azureOpenAIParameters": {
                        "resourceUri": aoai_endpoint.rstrip("/"),
                        "deploymentId": embedding,
                        "modelName": "text-embedding-3-large",
                    },
                }
            ],
            "profiles": [{"name": "pms-hnsw-aoai", "algorithm": "pms-hnsw", "vectorizer": "pms-aoai-vectorizer"}],
        },
        "semantic": {
            "defaultConfiguration": "pms-semantic",
            "configurations": [
                {
                    "name": "pms-semantic",
                    "prioritizedFields": {
                        "titleField": {"fieldName": "title"},
                        "prioritizedContentFields": [{"fieldName": "content"}],
                    },
                }
            ],
        },
    }


def main() -> None:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    endpoint = env("AZURE_SEARCH_ENDPOINT").rstrip("/")
    aoai = env("AZURE_OPENAI_ENDPOINT")
    embedding = os.environ.get("AZURE_AI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large")
    cred = DefaultAzureCredential(exclude_interactive_browser_credential=False)

    def headers() -> dict:
        return {"Authorization": f"Bearer {cred.get_token(SEARCH_SCOPE).token}", "Content-Type": "application/json"}

    def put(path: str, body: dict, api_version: str) -> None:
        url = f"{endpoint}/{path}?api-version={api_version}"
        resp = requests.put(url, headers=headers(), json=body, timeout=60)
        if resp.status_code >= 400:
            sys.exit(f"PUT {path} failed {resp.status_code}: {resp.text}")
        print(f"  PUT {path} -> {resp.status_code}")

    print("Search indexes ...")
    for spec in cfg["indexes"]:
        put(f"indexes/{spec['name']}", build_index(spec, cfg, aoai, embedding), cfg["indexApiVersion"])

    print("Foundry IQ knowledge sources ...")
    for ks in cfg["knowledgeSources"]:
        body = {
            "name": ks["name"],
            "kind": "searchIndex",
            "description": ks["description"],
            "searchIndexParameters": {
                "searchIndexName": ks["index"],
                "semanticConfigurationName": "pms-semantic",
                "sourceDataFields": [{"name": f} for f in ks.get("sourceDataFields", [])],
            },
        }
        put(f"knowledgesources/{ks['name']}", body, cfg["knowledgeApiVersion"])

    print("Foundry IQ knowledge bases ...")
    for kb in cfg["knowledgeBases"]:
        # model-free KB (minimal reasoning, extractive output): answer synthesis is done by the Foundry agents.
        body = {
            "name": kb["name"],
            "description": kb["description"],
            "knowledgeSources": [{"name": n} for n in kb["knowledgeSources"]],
            "retrievalReasoningEffort": {"kind": "minimal"},
            "outputMode": "extractiveData",
        }
        put(f"knowledgebases/{kb['name']}", body, cfg["knowledgeApiVersion"])

    seed_dir = ROOT / "samples" / "knowledge"
    if seed_dir.is_dir():
        seed(seed_dir, cfg, endpoint, headers, cred, aoai, embedding)
    else:
        print(f"no seed data at {seed_dir} – skipping document upload")


def seed(seed_dir: Path, cfg: dict, endpoint: str, headers, cred, aoai: str, embedding: str) -> None:
    embed = os.environ.get("SEED_EMBED", "true").lower() == "true"
    for spec in cfg["indexes"]:
        path = seed_dir / f"{spec['name']}.jsonl"
        if not path.exists():
            continue
        docs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if embed:
            token = cred.get_token(COGNITIVE_SCOPE).token
            for i in range(0, len(docs), 16):
                batch = docs[i : i + 16]
                for attempt in range(8):
                    r = requests.post(
                        f"{aoai.rstrip('/')}/openai/deployments/{embedding}/embeddings?api-version=2024-10-21",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"input": [f"{d.get('title', '')}\n{d.get('content', '')}"[:8000] for d in batch]},
                        timeout=120,
                    )
                    if r.status_code != 429:
                        break
                    time.sleep(int(r.headers.get("Retry-After", "0") or 0) or 2 ** attempt * 5)
                r.raise_for_status()
                for d, e in zip(batch, r.json()["data"]):
                    d["contentVector"] = e["embedding"]
        actions = [{"@search.action": "mergeOrUpload", **d} for d in docs]
        r = requests.post(
            f"{endpoint}/indexes/{spec['name']}/docs/index?api-version={cfg['indexApiVersion']}",
            headers=headers(),
            json={"value": actions},
            timeout=120,
        )
        if r.status_code >= 400:
            sys.exit(f"seed {spec['name']} failed {r.status_code}: {r.text}")
        print(f"  seeded {len(docs)} docs into {spec['name']}")


if __name__ == "__main__":
    main()
