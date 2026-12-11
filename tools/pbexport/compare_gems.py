"""(PBEXPORT1) Compare two PoB Gems.lua files entry by entry: entries removed, changed, added."""
import re
import sys


def entries(path):
    text = open(path, encoding="utf-8").read()
    parts = re.split(r'\n(?=\t\["Metadata/)', text)
    out = {}
    for p in parts[1:]:
        key = re.match(r'\t\["([^"]+)"\]', p).group(1)
        out[key] = p.rstrip().rstrip("}").rstrip()
    return out


old, new = entries(sys.argv[1]), entries(sys.argv[2])
removed = sorted(set(old) - set(new))
changed = sorted(k for k in set(old) & set(new) if old[k] != new[k])
added = sorted(set(new) - set(old))
print(f"old {len(old)} new {len(new)}: removed {len(removed)}, changed {len(changed)}, added {len(added)}")
for k in removed[:10]: print("REMOVED", k)
for k in changed[:10]: print("CHANGED", k)
