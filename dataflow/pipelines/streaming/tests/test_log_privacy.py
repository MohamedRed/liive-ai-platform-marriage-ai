"""Regression checks for active worker diagnostics using fictional inputs."""
import ast
import logging
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from dataflow.pipelines.streaming.transforms.answer_parsing import ParseAnswerStatementsDoFn
from dataflow.pipelines.streaming.utils.llm_helpers import parse_llm_json_output

ROOT = Path(__file__).resolve().parents[1]


class LogPrivacyTests(unittest.TestCase):
    def test_rejected_prompt_and_model_output_never_reach_diagnostics(self):
        parser = ParseAnswerStatementsDoFn("demo-just-married")
        marker = "synthetic-private-content"
        parser.client = MagicMock()
        parser.client.chat.completions.create.side_effect = ValueError(marker)
        with self.assertLogs(parser.logger, logging.DEBUG) as logs:
            for response in (marker, '{"statements": "' + marker + '"}',
                             '[{"facet":"bad","statement":"' + marker + '"}]'):
                rows, reason = parser._parse_llm_response_for_statements(response)
                self.assertEqual(rows, [])
                self.assertTrue(reason)
                self.assertNotIn(marker, reason)
            self.assertIsNone(parse_llm_json_output(marker, parser.logger))
            with self.assertRaisesRegex(RuntimeError, "^LLM call failed for answer parsing$") as failure:
                parser._get_statements_from_llm(marker, marker)
            self.assertTrue(failure.exception.__suppress_context__)
        self.assertNotIn(marker, repr([record.__dict__ for record in logs.records]))
        self.assertTrue(all(record.exc_info is None for record in logs.records))

    def test_transform_logs_only_use_static_messages_or_reviewed_metrics(self):
        metrics = {
            ("common.py", "self.logger.debug('%s: element type=%s', self.step_name, type(element).__name__)"),
            ("adaptive_refresh.py", "logger.info('matching_interval_shadow %s', json.dumps(decision, sort_keys=True))"),
        }
        for folder in ("transforms", "utils"):
            for path in (ROOT / folder).glob("*.py"):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
                    if isinstance(call.func, ast.Name):
                        self.assertNotEqual(call.func.id, "print", path.name)
                        continue
                    if not isinstance(call.func, ast.Attribute):
                        continue
                    name = call.func.attr
                    location = f"{path.name} line {call.lineno}"
                    self.assertNotIn(name, {"format_exc", "print_exc", "exception"}, location)
                    if name not in {"debug", "info", "warning", "warn", "error", "critical", "log"}:
                        continue
                    if (path.name, ast.unparse(call)) in metrics:
                        continue
                    self.assertFalse(call.keywords, location)
                    self.assertEqual(len(call.args), 1, location)
                    self.assertIsInstance(call.args[0], ast.Constant, location)
                    self.assertIsInstance(call.args[0].value, str, location)
