import pytest
from fastapi.testclient import TestClient

from app.main import app
from test_decision_context_api import decision_api_context


client = TestClient(app)


def report_url(business_id):
    return f"/api/v1/businesses/{business_id}/reports/business-intelligence"


def test_business_roles_can_read_business_intelligence_report(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]

    for role in ("owner", "manager", "analyst", "viewer"):
        response = client.get(
            report_url(business["id"]),
            headers=members[role]["headers"],
            params={"lookback_days": 28, "horizon_days": 7},
        )
        assert response.status_code == 200, f"{role}: {response.status_code} {response.text}"
        payload = response.json()
        assert payload["report_version"] == "1.0"
        assert payload["context"]["business_id"] == business["id"]
        assert payload["context"]["period"]["lookback_days"] == 28
        assert "market" in payload["context"]["data_quality"]
        assert payload["recommendations"]["validation"]["status"] in {
            "passed", "passed_with_suppressions", "no_recommendations"
        }


def test_non_member_and_unauthenticated_user_cannot_read_report(decision_api_context):
    business = decision_api_context["business"]
    outsider = decision_api_context["outsider"]

    denied = client.get(report_url(business["id"]), headers=outsider["headers"])
    unauthenticated = client.get(report_url(business["id"]))

    assert denied.status_code == 404
    assert unauthenticated.status_code == 401


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"lookback_days": 27}, 422),
        ({"lookback_days": 366}, 422),
        ({"horizon_days": 0}, 422),
        ({"horizon_days": 29}, 422),
    ],
)
def test_report_rejects_invalid_period_parameters(decision_api_context, params, expected):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    response = client.get(
        report_url(business["id"]),
        headers=owner["headers"],
        params=params,
    )
    assert response.status_code == expected
