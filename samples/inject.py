#!/usr/bin/env python3
"""Inject fictional demo signals into the PMS backend (concept section 12).

Uses only the Python standard library.

Examples::

    python samples/inject.py --list
    python samples/inject.py S02-STENT-TOD
    python samples/inject.py --scenario icd-cluster
    python samples/inject.py --scenario all --user admin
    python samples/inject.py --file samples/documents/S01_arztbrief_tavi.pdf --source HOSPITAL --jurisdiction IE
    python samples/inject.py S01-TAVI-THROMBOSE --as-document      # upload the PDF instead of the JSON
    python samples/inject.py --base-url https://<appgw>/api --token <entra-access-token> S02-STENT-TOD
    python samples/inject.py --candidates                        # all precedent candidates (no gold, Eval2 M6)
    python samples/inject.py --candidates PC1-SPINE-LITERATUR-EINZELFALL
    python samples/inject.py --testcases                         # generated test cases TC-15 ... (samples/testcases)
    python samples/inject.py --testcases TC-17-STENT-AEHNLICHER-FALL

Awareness/event dates are computed relative to today (``awarenessDaysAgo`` / ``eventDaysAgo`` in the sample file),
so deadlines in the demo are always current.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIGNALS = HERE / "signals"
DOCS = HERE / "documents"
CANDIDATES = HERE / "precedent_candidates"
TESTCASES = HERE / "testcases" / "signals"


def load_samples() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(SIGNALS.glob("*.json"))}


def load_candidates() -> dict[str, dict]:
    """Precedent candidates (docs/Lernkreislauf_Praezedenzfaelle.md section 10): no gold, the reviewers decide."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CANDIDATES.glob("*.json"))}


def load_testcases() -> dict[str, dict]:
    """Generated supplementary test cases (samples/testcases, docs/implementation/test-cases.md); not part of 'all'."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(TESTCASES.glob("*.json"))}


def build_signal(sample: dict, today: date) -> dict:
    sig = dict(sample["signal"])
    sig["awarenessDate"] = (today - timedelta(days=sample.get("awarenessDaysAgo") or 0)).isoformat()
    if sample.get("eventDaysAgo") is not None:
        sig["eventDate"] = (today - timedelta(days=sample["eventDaysAgo"])).isoformat()
    return sig


class Api:
    def __init__(self, base_url: str, user: str, token: str | None, insecure: bool = False, timeout: float = 60) -> None:
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.ctx = ssl._create_unverified_context() if insecure else None
        self.headers = {"Accept": "application/json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        else:
            self.headers["X-Demo-User"] = user

    def _send(self, req: urllib.request.Request) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            raise SystemExit(f"HTTP {exc.code} {req.full_url}: {exc.read().decode(errors='replace')[:500]}") from exc
        except urllib.error.URLError as exc:
            raise SystemExit(f"Backend nicht erreichbar ({self.base}): {exc.reason}") from exc

    def get_json(self, path: str) -> dict:
        return self._send(urllib.request.Request(self.base + path, method="GET", headers=self.headers))

    def wait_processed(self, res: dict, max_wait: float) -> dict:
        """Backend with SIGNAL_PROCESSING=async (Foundry default) answers RECEIVED and runs the agents in the background."""
        deadline = time.monotonic() + max_wait
        while res.get("status") in ("RECEIVED", "PROCESSING") and res.get("id") and time.monotonic() < deadline:
            time.sleep(5)
            res = self.get_json(f"/signals/{res['id']}")
        return res

    def post_json(self, path: str, body: dict) -> dict:
        data = json.dumps(body).encode()
        return self._send(urllib.request.Request(self.base + path, data=data, method="POST",
                                                 headers={**self.headers, "Content-Type": "application/json"}))

    def upload(self, file: Path, fields: dict[str, str]) -> dict:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in fields.items():
            if v:
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        ctype = mimetypes.guess_type(file.name)[0] or ("message/rfc822" if file.suffix == ".eml" else "text/plain")
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + file.read_bytes() + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        return self._send(urllib.request.Request(self.base + "/signals/upload", data=b"".join(parts), method="POST",
                                                 headers={**self.headers, "Content-Type": f"multipart/form-data; boundary={boundary}"}))


def report(name: str, res: dict, expected: dict | None = None, note: str | None = None) -> None:
    status = res.get("status")
    case = res.get("caseNumber") or res.get("caseId") or "-"
    dup = f" (Duplikat von {res.get('duplicateOf')})" if res.get("duplicateOf") else ""
    print(f"  {name:<34} -> Signal {status:<10} Fall {case}{dup}")
    if expected:
        print(f"  {'':<34}    erwartet: {json.dumps(expected, ensure_ascii=False)}")
    if note:
        print(f"  {'':<34}    Hinweis: {note}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("samples", nargs="*", help="Sample-IDs (Dateiname ohne .json)")
    ap.add_argument("--scenario", help="Szenario aus samples/scenarios.json (z. B. icd-cluster, all)")
    ap.add_argument("--list", action="store_true", help="Samples, Szenarien und Präzedenzfall-Kandidaten auflisten")
    ap.add_argument("--candidates", action="store_true",
                    help="Präzedenzfall-Kandidaten aus samples/precedent_candidates einspielen (ohne Namen: alle)")
    ap.add_argument("--testcases", action="store_true",
                    help="Generierte Testfälle aus samples/testcases/signals einspielen (ohne Namen: alle)")
    ap.add_argument("--file", type=Path, help="Beliebiges Dokument (PDF/TXT/EML) hochladen")
    ap.add_argument("--as-document", action="store_true", help="Für Samples mit Dokument das Dokument hochladen")
    ap.add_argument("--source", default="HOSPITAL", help="sourceType für --file")
    ap.add_argument("--jurisdiction", default="EU", help="jurisdiction für --file (EU|IE|GB|NI)")
    ap.add_argument("--base-url", default="http://localhost:8000/api")
    ap.add_argument("--user", default="dr.mueller", help="Demo-User (X-Demo-User), AUTH_MODE=demo")
    ap.add_argument("--token", help="Entra-ID Access Token (AUTH_MODE=entra)")
    ap.add_argument("--insecure", action="store_true", help="TLS-Zertifikat nicht prüfen (selbstsigniertes App-Gateway-Zertifikat)")
    ap.add_argument("--timeout", type=float, default=60, help="HTTP-Timeout in Sekunden (Foundry-Modus: höher setzen)")
    ap.add_argument("--wait", type=float, default=900,
                    help="Max. Sekunden auf die Hintergrundverarbeitung warten (async/Foundry-Modus; 0 = nicht warten)")
    ap.add_argument("--dry-run", action="store_true", help="Nur ausgeben, nicht senden")
    args = ap.parse_args(argv)

    samples = load_samples()
    candidates = load_candidates()
    testcases = load_testcases()
    scenarios = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
    if args.list:
        print("Samples:")
        for k, s in samples.items():
            print(f"  {k:<34} [{s['scenario']}] {s['signal']['title']}")
        print("Szenarien:")
        for k, v in scenarios.items():
            print(f"  {k:<14} {', '.join(v) if k != 'all' else f'{len(v)} Signale'}")
        print("Präzedenzfall-Kandidaten (--candidates, ohne Gold):")
        for k, s in candidates.items():
            print(f"  {k:<34} [{s['pattern']}] {s['signal']['title']}")
        if testcases:
            print("Generierte Testfälle (--testcases):")
            for k, s in testcases.items():
                print(f"  {k:<34} [{s['flow']}] {s['signal']['title']}")
        return 0
    if args.candidates and args.testcases:
        raise SystemExit("--candidates und --testcases schließen sich aus")
    if (args.candidates or args.testcases) and (args.scenario or args.file):
        raise SystemExit("--candidates/--testcases lassen sich nicht mit --scenario oder --file kombinieren")

    api = Api(args.base_url, args.user, args.token, args.insecure, args.timeout)
    today = date.today()
    if args.file:
        res = api.upload(args.file, {"sourceType": args.source, "jurisdiction": args.jurisdiction,
                                     "awarenessDate": today.isoformat(), "title": args.file.stem})
        report(args.file.name, api.wait_processed(res, args.wait) if args.wait else res)
        return 0

    names = list(args.samples)
    pool = candidates if args.candidates else testcases if args.testcases else samples
    if (args.candidates or args.testcases) and not names:
        names = list(pool)
    if args.scenario:
        if args.scenario not in scenarios:
            raise SystemExit(f"Unbekanntes Szenario {args.scenario}; verfügbar: {', '.join(scenarios)}")
        names += scenarios[args.scenario]
    if not names:
        ap.print_help()
        return 1
    for name in names:
        if name not in pool:
            hint = ("siehe --list" if args.candidates or args.testcases
                    else "siehe --list; Kandidaten nur mit --candidates, Testfälle nur mit --testcases")
            raise SystemExit(f"Unbekanntes Sample {name} ({hint})")
        sample = pool[name]
        sig = build_signal(sample, today)
        if args.dry_run:
            print(json.dumps(sig, ensure_ascii=False, indent=2))
            continue
        if args.as_document and sample.get("document"):
            res = api.upload(DOCS / sample["document"], {"sourceType": sig["sourceType"], "jurisdiction": sig["jurisdiction"],
                                                         "awarenessDate": sig["awarenessDate"], "title": sig["title"]})
        else:
            res = api.post_json("/signals", sig)
        res = api.wait_processed(res, args.wait) if args.wait else res
        if args.candidates:
            report(name, res, note=(sample.get("expected") or {}).get("note"))
        else:
            report(name, res, sample.get("expected"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
