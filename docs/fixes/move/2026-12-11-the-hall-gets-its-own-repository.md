# 2026-12-11 — the hall gets its own repository

The hall moved here from the suite's repository (its commit 44ca43b). This repository is public, the suite's is not.

An earlier cut that carried the file-by-file history was never published: older versions of the files held
written-out private paths, which the gates refuse, and a pushed history cannot be taken back. So the history here
starts clean: the gates first, then the hall as one commit taken from the suite's current tree. `moved.tsv` lists
where every file came from. The older history stays in the suite's repository.

Changed on the way in, and nothing else:

- paths that were written out are built at run time, or named by their variable;
- the inbox row's field `age` is `age_days` (the old name read as a secrets file extension);
- invented test data where the gates matched a real word;
- `install.sh` and `start.sh` are one-line shims to Python, and `valaskjalf.env.example` names every setting the
  code reads (`tests/test_contract.py` fails when one is missing);
- screenshots were left behind: a picture needs its owner's approval before it is published.
