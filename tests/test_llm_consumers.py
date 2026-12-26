import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch


_test_database = tempfile.TemporaryDirectory()
_previous_database_path = os.environ.get("SQLITE_DB_PATH")
os.environ["SQLITE_DB_PATH"] = os.path.join(_test_database.name, "newslens-test.db")
_dotenv_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
_original_exists = os.path.exists


def _exists_without_local_dotenv(path):
    if os.path.abspath(path) == _dotenv_path:
        return False
    return _original_exists(path)


with patch("os.path.exists", side_effect=_exists_without_local_dotenv):
    from backend import api, ranker, summarizer

if _previous_database_path is None:
    os.environ.pop("SQLITE_DB_PATH", None)
else:
    os.environ["SQLITE_DB_PATH"] = _previous_database_path


def _completion(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class ConsumerIntegrationTests(unittest.TestCase):
    def test_summarization_uses_shared_completion_and_preserves_output(self):
        response = _completion(
            '{"headline":"Clear headline for readers","summary":"A factual summary."}'
        )
        cluster = {
            "topic": "Public update",
            "category": "world",
            "articles": [
                {
                    "title": "Article title",
                    "description": "Article detail",
                    "source": "Example source",
                }
            ],
        }

        with patch.object(summarizer, "create_chat_completion", return_value=response) as call:
            result = summarizer.summarize_cluster(cluster)

        self.assertEqual(
            result, ("Clear headline for readers", "A factual summary.")
        )
        self.assertEqual(call.call_args.kwargs["max_tokens"], 520)
        self.assertIn("Article title", call.call_args.kwargs["messages"][0]["content"])

    def test_ranker_success_updates_scores_from_llm_order(self):
        rows = [
            {
                "id": 11,
                "headline": "First story",
                "topic": "First",
                "summary": "First summary",
                "category": "world",
                "sources": "[]",
            },
            {
                "id": 22,
                "headline": "Second story",
                "topic": "Second",
                "summary": "Second summary",
                "category": "economy",
                "sources": "[]",
            },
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
                ranker, "get_connection", side_effect=[read_connection, write_connection]
            ),
            patch.object(ranker, "create_chat_completion", return_value=_completion("[22,11]")) as call,
        ):
            ranker.rank_summaries_for_date("2026-12-26")

        self.assertEqual(
            [entry.args[1] for entry in write_cursor.execute.call_args_list],
            [(1000, 22), (999, 11)],
        )
        self.assertEqual(call.call_args.kwargs["max_tokens"], 120)

    def test_custom_summary_endpoint_keeps_success_response_shape(self):
        summary_row = {
            "id": 7,
            "topic": "Public update",
            "headline": "Existing headline",
            "summary": "Existing summary",
        }
        read_cursor = Mock()
        read_cursor.fetchone.side_effect = [None, summary_row]
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor
        write_connection = Mock()
        write_connection.cursor.return_value = Mock()

        with (
            patch.object(
                api, "get_connection", side_effect=[read_connection, write_connection]
            ),
            patch.object(
                api,
                "create_chat_completion",
                return_value=_completion("Updated summary text"),
            ) as call,
        ):
            response = api.app.test_client().post(
                "/api/summarize/custom",
                json={"summary_id": 7, "instruction": "Keep it concise"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "topic": "Public update",
                "headline": "Existing headline",
                "summary": "Updated summary text",
                "custom": True,
            },
        )
        self.assertEqual(call.call_args.kwargs["max_tokens"], 400)

    def test_custom_summary_endpoint_reports_missing_configuration_safely(self):
        summary_row = {
            "id": 7,
            "topic": "Public update",
            "headline": "Existing headline",
            "summary": "Existing summary",
        }
        read_cursor = Mock()
        read_cursor.fetchone.side_effect = [None, summary_row]
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor

        with (
            patch.object(api, "get_connection", return_value=read_connection),
            patch.dict(
                os.environ,
                {
                    "LLM_PROVIDER": "",
                    "LLM_BASE_URL": "",
                    "LLM_API_KEY": "never-return-this-secret",
                    "LLM_MODEL": "",
                },
            ),
        ):
            response = api.app.test_client().post(
                "/api/summarize/custom",
                json={"summary_id": 7, "instruction": "Keep it concise"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("LLM_PROVIDER", response.get_json()["error"])
        self.assertNotIn("never-return-this-secret", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
