#!/usr/bin/env python3
"""
Alfresco 5.2 - documentele dintr-un folder vizualizate de un utilizator
in ultimele N zile, pe baza auditului alfresco-access.

Necesita: pip install requests
Auditul trebuie sa fie activ (audit.enabled=true, audit.alfresco-access.enabled=true).

Exemplu:
  python alfresco_documente_vazute.py \
      --server http://SERVER:8080 \
      --admin admin --parola PAROLA \
      --user ion.popescu \
      --folder "/app:company_home/st:sites/cm:proiect/cm:documentLibrary/cm:Contracte/" \
      --zile 30 --csv rezultat.csv
"""
import argparse
import csv
import sys
import time
from datetime import datetime

import requests
from requests.auth import HTTPBasicAuth


def parse_args():
    p = argparse.ArgumentParser(description="Documente vizualizate de un utilizator intr-un folder (audit Alfresco).")
    p.add_argument("--server", required=True, help="ex: http://SERVER:8080")
    p.add_argument("--admin", required=True, help="utilizator admin pentru API")
    p.add_argument("--parola", required=True, help="parola adminului")
    p.add_argument("--user", required=True, help="utilizatorul cautat, ex: ion.popescu")
    p.add_argument("--folder", required=True,
                   help="calea QName a folderului, ex: /app:company_home/st:sites/cm:proiect/cm:documentLibrary/cm:Contracte/ "
                        "(spatiile se scriu _x0020_)")
    p.add_argument("--zile", type=int, default=30, help="cate zile in urma (implicit 30)")
    p.add_argument("--limit", type=int, default=100000, help="numar maxim de intrari audit citite")
    p.add_argument("--doar-descarcari", action="store_true",
                   help="numara doar citirile de continut (readContent), nu orice READ")
    p.add_argument("--csv", help="salveaza rezultatul si intr-un fisier CSV")
    return p.parse_args()


def main():
    a = parse_args()

    folder = a.folder if a.folder.endswith("/") else a.folder + "/"
    from_ms = int((time.time() - a.zile * 24 * 3600) * 1000)

    url = f"{a.server.rstrip('/')}/alfresco/service/api/audit/query/alfresco-access"
    params = {
        "user": a.user,
        "fromTime": from_ms,
        "verbose": "true",
        "limit": a.limit,
        "forward": "false",  # cele mai noi primele
    }

    try:
        r = requests.get(url, params=params, auth=HTTPBasicAuth(a.admin, a.parola), timeout=300)
        r.raise_for_status()
    except requests.RequestException as e:
        sys.exit(f"Eroare la interogarea auditului: {e}")

    entries = r.json().get("entries", [])

    # cale -> {ultima, numar}
    vazute = {}
    for e in entries:
        v = e.get("values") or {}
        path = v.get("/alfresco-access/transaction/path", "") or ""
        action = v.get("/alfresco-access/transaction/action", "") or ""
        subs = v.get("/alfresco-access/transaction/sub-actions", "") or ""

        if not path.startswith(folder):
            continue
        if a.doar_descarcari:
            if "readContent" not in subs:
                continue
        elif not (action == "READ" or "readContent" in subs):
            continue

        t = e.get("time", "")
        info = vazute.setdefault(path, {"ultima": t, "numar": 0})
        info["numar"] += 1
        if t > info["ultima"]:
            info["ultima"] = t

    rezultat = sorted(vazute.items(), key=lambda x: x[1]["ultima"], reverse=True)

    print(f"Intrari audit citite: {len(entries)}")
    print(f"Documente vizualizate de '{a.user}' in ultimele {a.zile} zile in {folder}: {len(rezultat)}\n")
    for path, info in rezultat:
        nume = path[len(folder):]
        print(f"{info['ultima']}  ({info['numar']}x)  {nume}")

    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["ultima_accesare", "nr_accesari", "document", "cale_completa"])
            for path, info in rezultat:
                w.writerow([info["ultima"], info["numar"], path[len(folder):], path])
        print(f"\nSalvat in {a.csv}")

    if len(entries) >= a.limit:
        print(f"\nAtentie: s-a atins limita de {a.limit} intrari; mareste --limit ca sa nu pierzi rezultate.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
