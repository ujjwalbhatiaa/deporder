"""deporder - build order for a dependency graph, with cycle reporting.

Input is a dependency spec, one package per line:

    app: web db
    web: http
    db: storage
    http:
    storage:

Everything after the colon is a dependency of the package before it.
Commas and whitespace both separate dependencies, "#" starts a comment, and a
dependency that never gets a line of its own is still treated as a node.
The input may also be JSON: {"app": ["web", "db"], "web": ["http"]}.

Output is a build order where every package comes after the packages it
depends on. Ties are broken alphabetically so the same input always produces
the same order. If the graph has a cycle, the cycle is reported and the exit
code is 2.

Standard library only.
"""

from __future__ import annotations

import argparse
import heapq
import json
import sys

__all__ = ["parse_spec", "toposort", "find_cycle", "order", "main"]


class CycleError(Exception):
    """Raised when the graph has no valid build order."""

    def __init__(self, cycle: list[str]) -> None:
        self.cycle = cycle
        super().__init__("cycle detected: " + " -> ".join(cycle))


def parse_spec(text: str) -> dict[str, list[str]]:
    """Parse a text or JSON dependency spec into {package: [dependencies]}."""
    stripped = text.strip()
    if not stripped:
        return {}
    if stripped.startswith("{"):
        raw = json.loads(stripped)
        if not isinstance(raw, dict):
            raise ValueError("JSON spec must be an object of package -> dependencies")
        graph: dict[str, list[str]] = {}
        for name, deps in raw.items():
            if isinstance(deps, str):
                deps = [deps]
            if not isinstance(deps, list):
                raise ValueError(f"dependencies for {name!r} must be a list")
            graph[str(name)] = [str(d) for d in deps]
        return graph
    graph = {}
    for lineno, line in enumerate(text.splitlines(), start=1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise ValueError(f"line {lineno}: expected 'package: dependencies'")
        name, _, rest = line.partition(":")
        name = name.strip()
        if not name:
            raise ValueError(f"line {lineno}: missing package name")
        deps = [d for d in rest.replace(",", " ").split() if d]
        graph.setdefault(name, []).extend(deps)
    return graph


def _normalise(graph: dict[str, list[str]]) -> dict[str, list[str]]:
    """Add missing nodes, drop duplicates and self-references stay as cycles."""
    out: dict[str, list[str]] = {}
    for name, deps in graph.items():
        seen: list[str] = []
        for dep in deps:
            if dep not in seen:
                seen.append(dep)
        out[name] = seen
    for deps in list(out.values()):
        for dep in deps:
            out.setdefault(dep, [])
    return out


def find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    """Return one cycle as a list of nodes (first node repeated at the end)."""
    graph = _normalise(graph)
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for dep in sorted(graph[node]):
            mark = state.get(dep, 0)
            if mark == 1:
                start = stack.index(dep)
                return stack[start:] + [dep]
            if mark == 0:
                found = visit(dep)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            found = visit(node)
            if found:
                return found
    return None


def toposort(graph: dict[str, list[str]]) -> list[str]:
    """Return dependencies-first order, alphabetical among ready packages."""
    graph = _normalise(graph)
    cycle = find_cycle(graph)
    if cycle:
        raise CycleError(cycle)
    dependents: dict[str, list[str]] = {node: [] for node in graph}
    remaining: dict[str, int] = {}
    for node, deps in graph.items():
        remaining[node] = len(deps)
        for dep in deps:
            dependents[dep].append(node)
    ready = [node for node, count in remaining.items() if count == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for dependent in sorted(dependents[node]):
            remaining[dependent] -= 1
            if remaining[dependent] == 0:
                heapq.heappush(ready, dependent)
    if len(order) != len(graph):
        cycle = find_cycle(graph)
        raise CycleError(cycle or [])
    return order


def order(graph: dict[str, list[str]], reverse: bool = False) -> list[str]:
    """Build order, or teardown order when reverse is True."""
    result = toposort(graph)
    return list(reversed(result)) if reverse else result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deporder",
        description="Print a dependencies-first build order for a dependency spec.",
    )
    parser.add_argument("path", nargs="?", help="spec file, or - / omitted for stdin")
    parser.add_argument("--json", action="store_true", help="print the order as JSON")
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="print teardown order (dependents before their dependencies)",
    )
    args = parser.parse_args(argv)

    if args.path in (None, "-"):
        text = sys.stdin.read()
    else:
        try:
            with open(args.path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            print(f"deporder: {exc}", file=sys.stderr)
            return 1

    try:
        graph = parse_spec(text)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"deporder: {exc}", file=sys.stderr)
        return 1

    try:
        result = order(graph, reverse=args.reverse)
    except CycleError as exc:
        print(f"deporder: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for name in result:
            print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
