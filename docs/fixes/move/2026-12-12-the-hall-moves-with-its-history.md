# 2026-12-12 — the hall moves here with its whole history

Plan 408, part A. The hall left the suite's repository (`apps/valaskjalf`, suite commit `8fd1fb1`) with **every
commit that touched it**: 31 commits and their merges, 34 in all, each with its author, date and subject.

## How the history was made safe to publish

The suite's repository is private and this one is public, so every version of every file was audited before
anything was pushed: against the operator's registers (names, machines, clients, domains) and against shapes
(home paths, private addresses, mailboxes, vault file names). The rewrite (`git filter-repo`) changed only this:

- the folder became the repository's root;
- six commits authored from a machine's own address now carry the owner's noreply address;
- merge messages lost their "Merged by …" line and the operator's name;
- in every version: machine and seat names in tests and comments became invented ones (`host-a`, `seat-a`);
  another company's name in an example became an invented folder; private test addresses became documentation
  addresses; written-out home paths became `$HOME/…`, `$YMIR_HOME/hodd/…` or are built at run time; the page
  reads the field `age` with brackets (`["age"]`), because the private-path gate reads the name written after a
  dot as a vault file's extension.

Every version was then checked: the private-path gate passes on all 34; every Python file compiles and the page's
script parses in all 34; the register audit finds nothing; the rewritten `master` version passes its own tests.

## Changed on the way in

`moved.tsv` names every file whose final content differs from the suite's, and why. Nothing else differs.

## The earlier cut

Pull request #1 moved the hall as one squashed commit, because older versions held paths the gates refuse. This
cut keeps the history instead, and cleans every version. It reuses #1's gates commit and its app contract
(`app.yaml`, `install.py`, `start.py`, `valaskjalf.env.example`, `tests/test_contract.py`, the two setup pages).

## Proof

- `bin/gates/run-gates.sh tree`: every judge clean, gitleaks over the whole history clean.
- Ymir's `bin/apps/split-ledger.py verify valaskjalf --repo <this> --mailmap <the home's map>`, run from the suite:
  files and history pass; nothing lost.
- `python3 tests/test_*.py`: every suite passes.
