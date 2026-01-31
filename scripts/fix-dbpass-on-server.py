#!/usr/bin/env python3
"""One-shot: met a jour database.url dans config depuis .dbpass. A executer sur node11 dans /opt/mailpilot."""
import yaml
import os
path = "/opt/mailpilot"
with open(os.path.join(path, ".dbpass")) as f:
    p = f.read().strip()
for name in ("config.prod.yaml", "config.yaml"):
    cfg = os.path.join(path, "config", name)
    if os.path.isfile(cfg):
        with open(cfg) as f:
            c = yaml.safe_load(f)
        c["database"]["url"] = f"postgresql://mailpilot:{p}@localhost:5432/mailpilot"
        with open(cfg, "w") as f:
            yaml.dump(c, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        print("updated", name)
print("done")
