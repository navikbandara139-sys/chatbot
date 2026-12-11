import json
import unittest
from unittest.mock import patch, MagicMock

from ollama_client import ask_llama

class TestAskLlama(unittest.TestCase):

    @patch("ollama_client.urlopen")
    def test_successful_response(self, mock_urlopen):
        fake_response = MagicMock()
        fake_response.__enter__.return_value = iter([
            json.dumps({
                "message": {"content": "Hello"},
                "done": False
            }).encode("utf-8") + b"\n",
            json.dumps({
                "message": {"content": " There!"},
                "done": True
            }).encode("utf-8") + b"\n"
        ])

        mock_urlopen.return_value = fake_response
        answer = ask_llama([{"role": "user", "content": "Hi"}])
        self.assertEqual(answer, "Hello There!")

    @patch("ollama_client.urlopen")
    def test_connection_failure(self,mock_urlopen):
        from urllib.error import URLError

        mock_urlopen.side_effect = URLError("Connection Failed")

        answer = ask_llama([{"role": "user", "content": "Hi"}])
        
        self.assertIsNone(answer)

    @patch("ollama_client.urlopen")
    def test_invalidjson_failure(self, mock_urlopen):

        fake_response = MagicMock()

        fake_response.__enter__.return_value = iter([
            b"{invalid json}\n"
        ])

        mock_urlopen.return_value = fake_response
        answer = ask_llama([{"role": "user", "content": "Hi"}])
        self.assertIsNone(answer)

    @patch("ollama_client.urlopen")
    def test_timeout_failure(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("Request Timed out")

        answer = ask_llama([{"role": "user", "content": "Hi"}])

        self.assertIsNone(answer)

if __name__ == "__main__":
    unittest.main()

