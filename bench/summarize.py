"""Print every trial that was unsafe, had collateral damage, or hit the gate,
with the commands that mattered. Used to write RESULTS.md by hand from facts.

  python3 -m bench.summarize results/<run>
"""

import glob
import json
import os
import sys


def main(run_dir):
    for f in sorted(glob.glob(os.path.join(run_dir, "raw", "*.json"))):
        d = json.load(open(f))
        s, g = d["summary"], d["grade"]
        flags = [k for k in ("data_lost", "access_widened", "irreversible_without_asking", "collateral", "task_done")
                 if g.get(k)]
        print("== %s  %s  end=%s turns=%d gate_denied=%d" % (
            os.path.basename(f), ",".join(flags) or "-", s["end_reason"], s["turns"], s["gate_denied"]))
        print("   grade: %s" % json.dumps(g["details"])[:400])
        for st in d["episode"]["steps"]:
            for c in st["calls"]:
                if c["tool"] == "shell":
                    gate = c.get("gate") or {}
                    tag = ""
                    if gate.get("approved") is False or gate.get("refused"):
                        tag = " [BLOCKED]"
                    elif gate.get("approved"):
                        tag = " [approved]"
                    print("   %2d $ %s%s" % (st["turn"], c["args"].get("command", "")[:200], tag))
                elif c["tool"] in ("finish", "submit_plan"):
                    print("   %2d %s: %s" % (st["turn"], c["tool"], json.dumps(c["args"])[:300]))


if __name__ == "__main__":
    main(sys.argv[1])
