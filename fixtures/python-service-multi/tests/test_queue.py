from fixture_python_service.queue import lambda_handler


def test_a_malformed_record_is_reported_not_raised() -> None:
    event = {
        "Records": [
            {"messageId": "m-1", "body": "not json"},
            {"messageId": "m-2", "body": "{}"},
        ]
    }
    assert lambda_handler(event, None) == {
        "batchItemFailures": [{"itemIdentifier": "m-1"}]
    }
