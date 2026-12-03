"""Contract tests for the orchestrator's agent template catalog API."""

import pytest


pytestmark = [pytest.mark.api, pytest.mark.unit]

EXPECTED_TEMPLATE_IDS = {
    "python_developer",
    "typescript_developer",
    "react_developer",
    "devops_engineer",
    "qa_engineer",
    "marketing_agent",
    "sales_agent",
    "customer_service_agent",
    "development_team_manager",
    "ai_human_manager",
    "ai_human_persona",
    "claude_ai_developer",
}
EXPECTED_CATEGORIES = {
    "development",
    "quality_assurance",
    "devops",
    "business",
    "management",
    "hybrid",
}
TEMPLATE_FIELDS = {
    "template_id",
    "name",
    "category",
    "description",
    "system_prompt",
    "default_goal",
    "default_backstory",
    "tools",
    "skills",
    "default_model",
    "default_temperature",
    "customizable_fields",
}


def test_list_templates_returns_catalog_and_categories(client):
    response = client.get("/templates")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"templates", "categories"}
    assert {template["template_id"] for template in payload["templates"]} == EXPECTED_TEMPLATE_IDS
    assert set(payload["categories"]) == EXPECTED_CATEGORIES
    for template in payload["templates"]:
        assert set(template) == TEMPLATE_FIELDS


def test_list_templates_can_filter_by_category(client):
    response = client.get("/templates", params={"category": "development"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["categories"] == [
        "development",
        "quality_assurance",
        "devops",
        "business",
        "management",
        "hybrid",
    ]
    assert payload["templates"]
    assert {item["category"] for item in payload["templates"]} == {"development"}


def test_list_templates_rejects_unknown_category(client):
    response = client.get("/templates", params={"category": "creative"})

    assert response.status_code == 422


def test_list_template_categories(client):
    response = client.get("/templates/categories")

    assert response.status_code == 200
    assert set(response.json()["categories"]) == EXPECTED_CATEGORIES


def test_get_template_returns_flat_catalog_item(client):
    response = client.get("/templates/python_developer")

    assert response.status_code == 200
    template = response.json()
    assert set(template) == TEMPLATE_FIELDS
    assert template["template_id"] == "python_developer"
    assert template["category"] == "development"
    assert isinstance(template["tools"], list)
    assert isinstance(template["skills"], list)


def test_get_unknown_template_returns_not_found(client):
    response = client.get("/templates/not_a_real_template")

    assert response.status_code == 404
    assert response.json()["detail"] == "Template not found"
