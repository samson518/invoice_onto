import json
from unittest.mock import MagicMock, patch

from agent.sandbox.sts import issue_sts_credentials


class TestSTS:
    @patch("agent.sandbox.sts.boto3")
    def test_issue_sts_returns_credentials(self, mock_boto3):
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "AK-TEST",
                "SecretAccessKey": "SK-TEST",
                "SessionToken": "TOKEN-TEST",
                "Expiration": "2026-01-01T00:00:00Z",
            }
        }

        result = issue_sts_credentials(
            endpoint="http://localhost:9000",
            access_key="ak",
            secret_key="sk",
            bucket="test-bucket",
            user_id="user-001",
            duration_seconds=7200,
        )

        assert result["access_key_id"] == "AK-TEST"
        assert result["secret_access_key"] == "SK-TEST"
        assert result["session_token"] == "TOKEN-TEST"
        assert "expiration" in result

    @patch("agent.sandbox.sts.boto3")
    def test_policy_contains_user_path(self, mock_boto3):
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "AK",
                "SecretAccessKey": "SK",
                "SessionToken": "T",
                "Expiration": "2026-01-01T00:00:00Z",
            }
        }

        issue_sts_credentials(
            endpoint="http://localhost:9000",
            access_key="ak",
            secret_key="sk",
            bucket="my-bucket",
            user_id="user-xyz",
        )

        call_args = mock_client.assume_role.call_args
        policy_json = call_args.kwargs.get("Policy") or call_args[1].get("Policy")
        policy = json.loads(policy_json)
        resources = policy["Statement"][0]["Resource"]
        assert any("user-xyz" in r for r in resources)

    @patch("agent.sandbox.sts.boto3")
    def test_duration_passed_correctly(self, mock_boto3):
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "AK",
                "SecretAccessKey": "SK",
                "SessionToken": "T",
                "Expiration": "2026-01-01T00:00:00Z",
            }
        }

        issue_sts_credentials(
            endpoint="http://localhost:9000",
            access_key="ak",
            secret_key="sk",
            bucket="bucket",
            user_id="u1",
            duration_seconds=3600,
        )

        call_args = mock_client.assume_role.call_args
        duration = call_args.kwargs.get("DurationSeconds") or call_args[1].get("DurationSeconds")
        assert duration == 3600
