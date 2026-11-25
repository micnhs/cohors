"""Configure Azure AI Content Understanding for the PMS pilot.

1. PATCH /contentunderstanding/defaults – maps the model deployments used by prebuilt/custom analyzers.
2. PUT  /contentunderstanding/analyzers/{id} for every JSON in infra/content-understanding/ and polls the operation.

Analyzer IDs: pms_clinical_letter, pms_hospital_report (CU analyzer IDs allow letters, digits, '.', '_' – no hyphens).
Auth: Entra ID (DefaultAzureCredential), caller needs 'Cognitive Services User' on the Foundry resource.
Env: CONTENT_UNDERSTANDING_ENDPOINT (azd output), optional CU_COMPLETION_MODEL (must be a CU-supported model, default gpt-6.1-sol),
CU_COMPLETION_DEPLOYMENT (default = AZURE_AI_CHAT_DEPLOYMENT / gpt-6.1-sol) /
AZURE_AI_EMBEDDING_DEPLOYMENT, CU_FORCE_RECREATE=true to delete + recreate existing analyzers.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests
from azure.identity import DefaultAzureCredential

API_VERSION = os.environ.get("CU_API_VERSION", "2025-11-01")
SCOPE = "https://cognitiveservices.azure.com/.default"
ANALYZER_DIR = Path(__file__).resolve().parents[1] / "content-understanding"


def main() -> None:
    endpoint = os.environ.get("CONTENT_UNDERSTANDING_ENDPOINT", "").rstrip("/")
    if not endpoint:
        sys.exit("missing CONTENT_UNDERSTANDING_ENDPOINT")
    # gpt-6.1-terra / gpt-6.2-astra are not CU-supported completion models -> CU uses gpt-6.1-sol.
    model = os.environ.get("CU_COMPLETION_MODEL", "gpt-6.1-sol")
    chat = os.environ.get("CU_COMPLETION_DEPLOYMENT") or os.environ.get("AZURE_AI_CHAT_DEPLOYMENT", "gpt-6.1-sol")
    emb = os.environ.get("AZURE_AI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large")
    cred = DefaultAzureCredential(exclude_interactive_browser_credential=False)

    def headers() -> dict:
        return {"Authorization": f"Bearer {cred.get_token(SCOPE).token}", "Content-Type": "application/json"}

    base = f"{endpoint}/contentunderstanding"

    print("Content Understanding defaults ...")
    defaults = {
        "modelDeployments": {
            model: chat,
            "text-embedding-3-large": emb,
            "prebuilt-analyzer-completion": chat,
            "prebuilt-analyzer-completion-mini": chat,
            "prebuilt-analyzer-embedding": emb,
        }
    }
    r = requests.patch(f"{base}/defaults?api-version={API_VERSION}", headers=headers(), json=defaults, timeout=60)
    if r.status_code >= 400:
        sys.exit(f"PATCH defaults failed {r.status_code}: {r.text}")
    print(f"  defaults -> {r.status_code}")

    for path in sorted(ANALYZER_DIR.glob("*.json")):
        analyzer_id = path.stem
        body = json.loads(path.read_text(encoding="utf-8"))
        body["models"] = {"completion": model, "embedding": "text-embedding-3-large"}
        url = f"{base}/analyzers/{analyzer_id}?api-version={API_VERSION}"

        existing = requests.get(url, headers=headers(), timeout=60)
        if existing.status_code == 200:
            if os.environ.get("CU_FORCE_RECREATE", "false").lower() != "true":
                print(f"  analyzer {analyzer_id} exists – skipped (CU_FORCE_RECREATE=true to replace)")
                continue
            requests.delete(url, headers=headers(), timeout=60).raise_for_status()
            print(f"  analyzer {analyzer_id} deleted for recreation")

        r = requests.put(url, headers=headers(), json=body, timeout=60)
        if r.status_code >= 400:
            sys.exit(f"PUT analyzer {analyzer_id} failed {r.status_code}: {r.text}")
        op = r.headers.get("Operation-Location")
        print(f"  analyzer {analyzer_id} -> {r.status_code}, polling ...")
        while op:
            time.sleep(3)
            s = requests.get(op, headers=headers(), timeout=60)
            s.raise_for_status()
            status = s.json().get("status", "").lower()
            if status in ("succeeded", "ready"):
                print(f"  analyzer {analyzer_id} ready")
                break
            if status in ("failed", "canceled", "cancelled"):
                sys.exit(f"analyzer {analyzer_id} {status}: {s.text}")


if __name__ == "__main__":
    main()
