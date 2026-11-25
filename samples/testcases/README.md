# Generierte Testfälle TC-15 … TC-26

Fiktive Ergänzungsfälle zu den 21 Demo-Signalen in `samples/signals`. Katalog, erwartete
und gemessene Ergebnisse sowie Abdeckungsmatrix stehen im Kapitel
[docs/implementation/test-cases.md](../../docs/implementation/test-cases.md).

| Pfad | Inhalt |
|---|---|
| `generate_testcases.py` | Generator (fester Seed, offline, liest `samples/seed`) |
| `manifest.json` | Alle Fälle TC-01 … TC-26 mit Zweck, Signalen, Flow, Erwartung |
| `signals/` | 12 generierte Signale mit `expected`-Block |
| `products/` | Produktsteckbrief je Fall (Produkt, Charge, Bescheinigung, Exposure, technische Doku) |
| `documents/` | Nachreichungen zum Fall TC-15 (vage Mitteilung) |
| `run_testcases.py` | Messtreiber gegen den lokalen Stack, schreibt `results.json`; `--variant gateway-fix` prüft die Gateway-Korrektur (unvollständige MIR ohne UDI-DI, unveränderter Neuversand nach NACK) und schreibt nach `--out` (`results-gateway-fix.json`) |

```powershell
python samples/testcases/generate_testcases.py
python samples/inject.py --testcases            # nur einspielen
python samples/testcases/run_testcases.py --base-url <api> --gateway <gateway>
```

`inject.py --scenario all` liefert unverändert genau die 21 Signale aus `samples/signals`.

Voraussetzung für `run_testcases.py`: Das Gateway läuft mit `SIM_ADMIN_ENABLED=true`, denn die Simulator-Admin-API ist standardmäßig aus und antwortet mit 404. `/sim/admin` braucht keinen Schlüssel. Für `--variant gateway-fix` braucht der Treiber den Gateway-Schlüssel, entweder über `--gateway-api-key` oder über die Umgebungsvariable `GATEWAY_API_KEY`. Er sendet ihn als `X-API-Key` nur an das Gateway.
