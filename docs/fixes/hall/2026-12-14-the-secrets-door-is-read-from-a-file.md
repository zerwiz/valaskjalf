# 2026-12-14 — the secrets door is read from a private file

**Why.** Ymir's vault door stops printing values (P-0105, zerwiz/ymir#1190): `hodd.sh emit` writes only to a private
file named with `--out`. `wires.py` read the door's output and would have got nothing.

**What.** `wires._door_lines` calls an `emit` door with `--out <file>` in a private temp folder and removes it at once.
It still reads the output of an older `emit`, or of any other declared door, so this can ship before the Ymir change.

**Proof.** `python3 tests/test_secrets_door.py` plants a fake value behind both kinds of door.

**Order.** Merge and deploy this **before** zerwiz/ymir#1190 is deployed.
