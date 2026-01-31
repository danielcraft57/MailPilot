#!/usr/bin/env python3
"""Met a jour database.url dans config.prod.yaml et config.yaml avec le mot de passe depuis .dbpass.
Usage: depuis /opt/mailpilot : python scripts/update-config-dbpass.py
Si .dbpass n'existe pas, exécuter scripts/create-pg-user-node11.sh (sur node11) pour le créer."""
import os
import sys
import yaml

path = "/opt/mailpilot"
dbpass_file = os.path.join(path, ".dbpass")
if not os.path.isfile(dbpass_file):
    print("Erreur: .dbpass introuvable dans /opt/mailpilot")
    print("Sur node11, exécuter: sudo ./scripts/create-pg-user-node11.sh (puis chown pi:pi /opt/mailpilot/.dbpass)")
    sys.exit(1)
with open(dbpass_file) as f:
    p = f.read().strip()
if not p:
    print("Erreur: .dbpass est vide")
    sys.exit(1)
for name in ("config.prod.yaml", "config.yaml"):
    cfg = path + "/config/" + name
    try:
        with open(cfg) as f:
            c = yaml.safe_load(f)
    except FileNotFoundError:
        continue
    c["database"]["url"] = f"postgresql://mailpilot:{p}@localhost:5432/mailpilot"
    with open(cfg, "w") as f:
        yaml.dump(c, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    print(f"updated {name}")
print("done")
