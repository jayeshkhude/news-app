import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend import database

_test_db = tempfile.TemporaryDirectory()
database.DB_PATH = os.path.join(_test_db.name, "newslens-test.db")
from backend import api, ranker, summarizer


def _completion(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class LLMConsumerTests(unittest.TestCase):
    def test_summarization_uses_central_completion(self):
        cluster = {
            "topic": "Topic",
            "category": "world",
            "articles": [{"title": "Title", "description": "Description", "source": "Source"}],
        }
        with patch.object(
            summarizer,
            "create_chat_completion",
            return_value=_completion(
                '{"headline":"Clear headline for readers","summary":"A factual summary."}'
            ),
        ) as call:
            result = summarizer.summarize_cluster(cluster)
        self.assertEqual(result, ("Clear headline for readers", "A factual summary."))
        self.assertEqual(call.call_args.kwargs["max_tokens"], 520)

    def test_ranker_uses_llm_order(self):
        rows = [
            {"id": 11, "headline": "First", "topic": "First", "summary": "First",
             "category": "world", "sources": "[]"},
            {"id": 22, "headline": "Second", "topic": "Second", "summary": "Second",
             "category": "economy", "sources": "[]"},
        ]
        read_cursor = Mock()
        read_cursor.fetchall.return_value = rows
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor
        write_cursor = Mock()
        write_connection = Mock()
        write_connection.cursor.return_value = write_cursor
        with (
            patch.object(
                ranker, "get_connection",
                side_effect=[read_connection, write_connection],
            ),
            patch.object(
                ranker, "create_chat_completion",
                return_value=_completion("[22,11]"),
            ),
        ):
            ranker.rank_summaries_for_date("2026-12-26")
        self.assertEqual(
            [call.args[1] for call in write_cursor.execute.call_args_list],
            [(1000, 22), (999, 11)],
        )

    def test_custom_summary_api_success_shape(self):
        row = {
            "id": 7,
            "topic": "Topic",
            "headline": "Existing headline",
            "summary": "Existing summary",
        }
        read_cursor = Mock()
        read_cursor.fetchone.side_effect = [None, row]
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor
        write_connection = Mock()
        write_connection.cursor.return_value = Mock()
        with (
            patch.object(
                api, "get_connection",
                side_effect=[read_connection, write_connection],
            ),
            patch.object(
                api, "create_chat_completion",
                return_value=_completion("Updated summary"),
            ),
        ):
            response = api.app.test_client().post(
                "/api/summarize/custom",
                json={"summary_id": 7, "instruction": "Keep it concise"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "topic": "Topic",
                "headline": "Existing headline",
                "summary": "Updated summary",
                "custom": True,
            },
        )

    def test_custom_summary_missing_config_is_safe(self):
        row = {
            "id": 7,
            "topic": "Topic",
            "headline": "Headline",
            "summary": "Existing summary",
        }
        cursor = Mock()
        cursor.fetchone.side_effect = [None, row]
        connection = Mock()
        connection.cursor.return_value = cursor
        with (
            patch.object(api, "get_connection", return_value=connection),
            patch.dict(os.environ, {
                "LLM_PROVIDER": "",
                "LLM_BASE_URL": "",
                "LLM_API_KEY": "do-not-return",
                "LLM_MODEL": "",
            }),
        ):
            response = api.app.test_client().post(
                "/api/summarize/custom",
                json={"summary_id": 7, "instruction": "Keep it concise"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("do-not-return", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
