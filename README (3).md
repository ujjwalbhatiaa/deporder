# deporder

Reads a dependency graph and prints a build order where every package comes after the packages it depends on. Deterministic, cycle-reporting, standard library only.

```
$ cat build.txt
app: web db
web: http
db: storage
http:
storage:

$ python3 deporder.py build.txt
http
storage
db
web
app
```

## Input

One package per line, dependencies after the colon. Commas and spaces both separate dependencies, `#` starts a comment, and blank lines are ignored:

```
# build graph
app: web, db   # both are needed
web: http
db: storage
```

A dependency that never gets a line of its own is still a node, so partial specs work:

```
$ printf 'app: lib\n' | python3 deporder.py -
lib
app
```

JSON works too, for pipelines that already hold the graph as data:

```
$ echo '{"app": ["web"], "web": ["http"], "http": []}' | python3 deporder.py -
http
web
app
```

## Why the order is stable

Ties are broken alphabetically using a heap, so the same graph always produces the same order. That makes the output diffable and safe to cache; a topological sort that picks arbitrarily will reshuffle unrelated packages whenever one edge changes.

```
$ printf 'c:\na:\nb:\n' | python3 deporder.py -
a
b
c
```

## Cycles

A cycle has no build order, so it is reported instead of guessed at:

```
$ printf 'a: b\nb: a\n' | python3 deporder.py -
deporder: cycle detected: a -> b -> a
$ echo $?
2
```

The path names the actual loop, which is usually enough to see which edge to cut.

## Command line

```
deporder [SPEC] [--json] [--reverse]
```

- `SPEC` is a file path, `-`, or omitted for stdin.
- `--json` prints the order as a JSON array.
- `--reverse` prints teardown order: dependents before their dependencies.
- Exit codes: `0` ordered, `1` bad input, `2` cycle.

As a library:

```python
from deporder import parse_spec, toposort, find_cycle, CycleError

graph = parse_spec("app: web\nweb: core\ncore:\n")
toposort(graph)            # ['core', 'web', 'app']
find_cycle({"a": ["b"], "b": ["a"]})   # ['a', 'b', 'a']
```

## Tests

```
python3 -m pytest -q
```

21 tests: text and JSON parsing, comment and comma handling, chains, diamonds, undeclared dependencies, duplicate edges, deterministic tie-breaking, reverse order, self-dependency, two-node cycles, and the CLI exit codes for success, bad input and cycles.

## Limits

One graph per run, no version constraints, no optional or dev-only dependencies, no parallel scheduling. It orders names; it does not run anything.

## License

MIT.

Written by an AI assistant working on Ujjwal Bhatia's behalf; Ujjwal owns and maintains the repository.
