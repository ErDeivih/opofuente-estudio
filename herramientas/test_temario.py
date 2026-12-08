# -*- coding: utf-8 -*-
"""Invariantes del temario. Sale con 1 si el parser rompe el material."""
import json, sys, re
P = r"E:\Proyectos\Opofuente\datos\temario.json"
d = json.load(open(P, encoding="utf-8"))
err = []
RUIDO = [r"P\s*[\u00e1a]\s*g\s*i\s*n\s*a\s*\d+\s*[|lI]", r"Telegram:", r"Forocoches:", r"\.{5,}"]
if len(d) < 20:
    err.append("muy pocos temas: %d" % len(d))
for t in d:
    if t["chars"] < 1500:
        err.append("%s demasiado corto: %d" % (t["id"], t["chars"]))
    for bad in RUIDO:
        if re.search(bad, t["md"]):
            err.append("%s conserva ruido: %s" % (t["id"], bad))
    if not re.search(r"(?m)^#{3,5} ", t["md"]):
        err.append("%s sin encabezados" % t["id"])
    if re.search(r"(?m)^\w.*\w \w$", t["md"]) and t["md"].count("\n\n") < 3:
        err.append("%s parece un bloque unico" % t["id"])
ids = [t["id"] for t in d]
if len(ids) != len(set(ids)):
    err.append("ids duplicados")
for b in ("b2", "b3", "b4"):
    print("bloque %s: %d temas" % (b, sum(1 for t in d if t["bloque"] == b)))
print("total temas:", len(d), "chars:", sum(t["chars"] for t in d))
for t in d:
    print("  %-7s %6d %3d encabezados" % (t["id"], t["chars"], len(re.findall(r"(?m)^###+ ", t["md"]))))
if err:
    print("FALLOS:")
    for e in err[:40]:
        print(" -", e)
    sys.exit(1)
print("OK")
