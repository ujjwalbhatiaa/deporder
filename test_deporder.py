import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import deporder


class ParseTest(unittest.TestCase):
    def test_text_spec(self):
        graph = deporder.parse_spec("app: web db\nweb: http\ndb: storage\n")
        self.assertEqual(graph["app"], ["web", "db"])
        self.assertEqual(graph["web"], ["http"])

    def test_comments_and_commas(self):
        text = "# build graph\napp: web, db  # both\ndb:\nweb:\n"
        graph = deporder.parse_spec(text)
        self.assertEqual(graph, {"app": ["web", "db"], "db": [], "web": []})

    def test_json_spec(self):
        graph = deporder.parse_spec('{"app": ["web"], "web": []}')
        self.assertEqual(graph, {"app": ["web"], "web": []})

    def test_json_string_dependency(self):
        self.assertEqual(deporder.parse_spec('{"app": "web"}'), {"app": ["web"]})

    def test_missing_colon_is_an_error(self):
        with self.assertRaises(ValueError):
            deporder.parse_spec("app web\n")

    def test_empty(self):
        self.assertEqual(deporder.parse_spec("   \n"), {})


class OrderTest(unittest.TestCase):
    def test_chain(self):
        graph = {"app": ["web"], "web": ["http"], "http": []}
        self.assertEqual(deporder.toposort(graph), ["http", "web", "app"])

    def test_diamond_is_deterministic(self):
        graph = {"app": ["web", "db"], "web": ["core"], "db": ["core"], "core": []}
        self.assertEqual(deporder.toposort(graph), ["core", "db", "web", "app"])

    def test_independent_nodes_are_alphabetical(self):
        graph = {"c": [], "a": [], "b": []}
        self.assertEqual(deporder.toposort(graph), ["a", "b", "c"])

    def test_undeclared_dependency_becomes_a_node(self):
        graph = {"app": ["lib"]}
        self.assertEqual(deporder.toposort(graph), ["lib", "app"])

    def test_duplicate_dependencies_are_collapsed(self):
        graph = {"app": ["lib", "lib"], "lib": []}
        self.assertEqual(deporder.toposort(graph), ["lib", "app"])

    def test_reverse_order(self):
        graph = {"app": ["web"], "web": []}
        self.assertEqual(deporder.order(graph, reverse=True), ["app", "web"])

    def test_empty_graph(self):
        self.assertEqual(deporder.toposort({}), [])


class CycleTest(unittest.TestCase):
    def test_two_node_cycle(self):
        cycle = deporder.find_cycle({"a": ["b"], "b": ["a"]})
        self.assertIsNotNone(cycle)
        self.assertEqual(cycle[0], cycle[-1])
        self.assertEqual(set(cycle), {"a", "b"})

    def test_self_dependency(self):
        self.assertEqual(deporder.find_cycle({"a": ["a"]}), ["a", "a"])

    def test_toposort_raises_with_cycle(self):
        with self.assertRaises(deporder.CycleError) as ctx:
            deporder.toposort({"a": ["b"], "b": ["a"]})
        self.assertEqual(set(ctx.exception.cycle), {"a", "b"})

    def test_acyclic_has_no_cycle(self):
        self.assertIsNone(deporder.find_cycle({"a": ["b"], "b": []}))


class CliTest(unittest.TestCase):
    def test_json_output(self):
        buf = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("app: web\nweb:\n")), redirect_stdout(buf):
            code = deporder.main(["-", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue()), ["web", "app"])

    def test_cycle_exit_code(self):
        err = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("a: b\nb: a\n")), redirect_stderr(err):
            code = deporder.main(["-"])
        self.assertEqual(code, 2)
        self.assertIn("cycle detected", err.getvalue())

    def test_parse_error_exit_code(self):
        err = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("nonsense line\n")), redirect_stderr(err):
            code = deporder.main(["-"])
        self.assertEqual(code, 1)

    def test_plain_output_order(self):
        buf = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("app: web\nweb: core\ncore:\n")), redirect_stdout(buf):
            code = deporder.main(["-"])
        self.assertEqual(code, 0)
        self.assertEqual(buf.getvalue().split(), ["core", "web", "app"])


if __name__ == "__main__":
    unittest.main()
