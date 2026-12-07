import asyncio
import json
from unittest.mock import AsyncMock, patch
import pytest
from services.common_ticket_issues import llm_common_issue_report

ROWS = [
    {"ticketNo": "AI9001", "description": "Joule icon missing", "status": "Open"},
    {"ticketNo": "AI9001", "description": "Joule icon missing", "status": "Assigned"},
    {"ticketNo": "AI9002", "description": "Assistant tile has disappeared", "status": "Closed"},
    {"ticketNo": "AI9003", "description": None},
]


def test_model_groups_paraphrases_and_python_counts_unique_tickets():
    output = {"groups": [{"representative_id": "AI9001", "ticket_ids": ["AI9001", "AI9002"]}]}
    with patch("services.common_ticket_issues._call_llm", new=AsyncMock(return_value=json.dumps(output))):
        report, rows = asyncio.run(llm_common_issue_report(ROWS))
    assert len(rows) == 3 and "**2 tickets**" in report
    assert "1 tickets had missing" in report


@pytest.mark.parametrize("groups", [
    [{"representative_id": "AI9001", "ticket_ids": ["AI9001", "FAKE9001"]}],
    [{"representative_id": "AI9001", "ticket_ids": ["AI9001", "AI9001", "AI9002"]}],
    [{"representative_id": "AI9001", "ticket_ids": ["AI9001"]}],
])
def test_invalid_or_incomplete_model_membership_is_rejected(groups):
    with patch("services.common_ticket_issues._call_llm", new=AsyncMock(return_value=json.dumps({"groups": groups}))):
        with pytest.raises(ValueError):
            asyncio.run(llm_common_issue_report(ROWS))
