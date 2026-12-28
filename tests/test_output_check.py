import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from output_check import (audit, check_schema, ContractError, parse_json,
                          ParseError, validate)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "examples/contract.json").read_text())


class ContractTests(unittest.TestCase):
    def test_clean(self):
        report = audit(SCHEMA, (ROOT / "examples/passing.json").read_text())
        self.assertEqual((report["passed"], report["findings"]), (1, 0))

    def test_batch(self):
        report = audit(SCHEMA, (ROOT / "examples/batch.ndjson").read_text(), True)
        self.assertEqual((report["records"], report["failed"], report["findings"]), (3, 2, 5))
        self.assertEqual([x["code"] for x in report["results"][1]["findings"]],
                         ["type", "enum", "type"])

    def test_unknown_keyword_not_ignored(self):
        with self.assertRaises(ContractError):
            check_schema({"type": "string", "pattern": "^x$"})

    def test_malformed_schema(self):
        for schema in ({"type": []}, {"type": ["string", "string"]}, {"type": "object", "required": ["bad"]},
                       {"type": "object", "additionalProperties": {}}, {"type": "array"}, {"type": "number", "enum": []},
                       {"type": "string", "properties": {}}, {"type": "object", "required": [42]}):
            with self.subTest(schema=schema), self.assertRaises(ContractError):
                check_schema(schema)

    def test_numeric_semantics(self):
        self.assertFalse(validate(parse_json("1.0"), {"type": "integer"}))
        self.assertTrue(validate(True, {"type": "integer"}))
        self.assertTrue(validate(parse_json("1.2"), {"type": "integer"}))
        self.assertFalse(validate(parse_json("1e9999"), {"type": "number"}))

    def test_enum_type_identity(self):
        self.assertTrue(validate(True, {"type": ["integer", "boolean"], "enum": [1]}))
        self.assertFalse(validate(parse_json("1.0"), {"type": "integer", "enum": [1]}))
        self.assertTrue(validate({"a": True}, {"type": "object", "enum": [{"a": 1}]}))

    def test_null_union(self):
        for value in (None, "ok"):
            self.assertEqual(validate(value, {"type": ["string", "null"]}), [])
        self.assertTrue(validate(0, {"type": ["string", "null"]}))

    def test_pointer_escape(self):
        schema = {"type": "object", "properties": {"a/~": {"type": "array", "items": {"type": "number"}}}}
        self.assertEqual(validate({"a/~": ["wrong"]}, schema)[0]["path"], "/a~1~0/0")

    def test_strict_parse(self):
        for text in ('{"x":1,"x":2}', 'NaN', 'Infinity', 'not JSON', '"\\ud800"'):
            with self.subTest(text=text), self.assertRaises(ParseError):
                parse_json(text)

    def test_ndjson_uses_physical_lines(self):
        report = audit({"type": "string"}, '"first"\n\n"one\u2028two"\nwrong\n', True)
        self.assertEqual([r["record"] for r in report["results"]], [1, 3, 4])
        self.assertEqual((report["passed"], report["failed"]), (2, 1))

    def test_empty_ndjson(self):
        with self.assertRaises(ParseError):
            audit({"type": "string"}, "\n\n", True)

    def test_nested_schema_checks(self):
        with self.assertRaises(ContractError):
            check_schema({"type": "array", "items": {"type": "string", "unsupported": 1}})

    def test_optional_properties_and_default_unknown(self):
        schema = {"type": "object", "properties": {"optional": {"type": "string"}}}
        check_schema(schema)
        self.assertFalse(validate({"extra": 1}, schema))


class CliTests(unittest.TestCase):
    def run_cli(self, schema, records, *flags):
        return subprocess.run([sys.executable, str(ROOT / "output_check.py"), str(schema),
                               str(records), *flags], capture_output=True, text=True)

    def test_cli_pass_and_fail(self):
        s = ROOT / "examples/contract.json"
        result = self.run_cli(s, ROOT / "examples/passing.json")
        self.assertEqual(result.returncode, 0)
        self.assertIn("1 passed", result.stdout)
        result = self.run_cli(s, ROOT / "examples/batch.ndjson", "--ndjson", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["findings"], 5)

    def test_cli_limit(self):
        result = self.run_cli(ROOT / "examples/contract.json", ROOT / "examples/batch.ndjson",
                              "--ndjson", "--max-findings", "0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("5 more finding", result.stdout)
        self.assertNotIn("record 2", result.stdout)

    def test_cli_input_error_and_value_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrong.json"
            path.write_text('{"type":"bogus"}')
            result = self.run_cli(path, ROOT / "examples/passing.json")
            self.assertEqual(result.returncode, 2)
            path.write_text('{"ticket_id":"redacted","priority":"do-not-log-value","confidence":1,"tags":[]}')
            result = self.run_cli(ROOT / "examples/contract.json", path)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("do-not-log-value", result.stdout + result.stderr)

    def test_cli_duplicate_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrong.json"
            path.write_text('{"x":1,"x":2}')
            result = self.run_cli(ROOT / "examples/contract.json", path, "--json")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["results"][0]["findings"][0]["code"], "json")
