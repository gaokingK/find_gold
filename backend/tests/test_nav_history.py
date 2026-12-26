from io import BytesIO

from app.utils.nav_csv import parse_nav_history_csv
from factories import create_fund, create_nav_history


def test_parse_nav_history_csv_successs():
    content = b"fund_code,nav_date,nav\n000001,2026-09-30,1.2345\n"

    rows, errors = parse_nav_history_csv(BytesIO(content))

    assert errors == []
    assert len(rows) == 1
    assert rows[0]["fund_code"] == "000001"
    assert rows[0]["nav_date"].isoformat() == "2026-09-30"
    assert str(rows[0]["nav"]) == "1.2345"


def test_parse_nav_history_csv_supports_utf8_bom():
    content = b"\xef\xbb\xbffund_code,nav_date,nav\n000001,2026-09-30,1.2345\n"

    rows, errors = parse_nav_history_csv(BytesIO(content))

    assert errors == []
    assert rows[0]["fund_code"] == "000001"


def test_parse_nav_history_csv_reports_row_errors():
    content = (
        b"fund_code,nav_date,nav\n"
        b"000001,2026/09/30,1.2345\n"
        b",2026-09-30,1.2345\n"
        b"000002,2026-09-39,0\n"
    )

    rows, errors = parse_nav_history_csv(BytesIO(content))

    assert rows is None
    assert len(errors) >= 3


def test_parse_nav_history_csv_rejects_duplicate_key():
    content = (
        b"fund_code,nav_date,nav\n"
        b"000001,2026-09-30,1.2345\n"
        b"000001,2026-09-30,1.2345\n"
    )

    rows, errors = parse_nav_history_csv(BytesIO(content))

    assert rows is None
    assert any("重复" in error["message"] for error in errors)


def create_csv_file(content: str):
    return {
        "file": (
            BytesIO(content.encode("utf-8")),
            "nav_history.csv"
        )
    }


def test_import_nav_history_csv_success(client):
    fund = create_fund(
        client,
        name="净值导入基金",
        fund_code="NAV000001"
    )

    csv_content = (
        "fund_code,nav_date,nav\n"
        f"{fund['fund_code']},2026-09-29,1.2000\n"
        f"{fund['fund_code']},2026-09-30,1.2345\n"
    )

    response = client.post(
        "/api/v1/nav-history/import",
        data=create_csv_file(csv_content),
        content_type="multipart/form-data"
    )
    body = response.get_json()

    assert response.status_code == 200
    assert body["code"] == 0
    assert body["data"]["total_rows"] == 2
    assert body["data"]["processed_rows"] == 2


def test_import_nav_history_csv_rejects_invalid_row(client):
    fund = create_fund(
        client,
        name="净值导入失败基金",
        fund_code="NAV000002"
    )

    csv_content = (
        "fund_code,nav_date,nav\n"
        f"{fund['fund_code']},2026-09-29,1.2000\n"
        f"{fund['fund_code']},2026-09-30,0\n"
    )

    response = client.post(
        "/api/v1/nav-history/import",
        data=create_csv_file(csv_content),
        content_type="multipart/form-data"
    )
    body = response.get_json()

    assert response.status_code == 400
    assert body["code"] == "VALIDATION_ERROR"


def test_import_nav_history_csv_rejects_unknown_fund_code(client):
    csv_content = (
        "fund_code,nav_date,nav\n"
        "NOT_EXIST,2026-09-30,1.2345\n"
    )

    response = client.post(
        "/api/v1/nav-history/import",
        data=create_csv_file(csv_content),
        content_type="multipart/form_data"
    )
    body = response.get_json()

    assert response.status_code == 400
    assert body["code"] == "VALIDATION_ERROR"


def test_list_nav_history_returns_empty_when_no_match(client):
    response = client.get("/api/v1/nav-history")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["items"] == []
    assert body["data"]["total"] == 0

    response = client.get("/api/v1/nav-history?fund_id=999999")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["items"] == []
    assert body["data"]["total"] == 0


def test_list_nav_history_returns_created_records(client):
    fund = create_fund(client, name="净值列表基金", fund_code="NAVLIST01")
    create_nav_history(client, fund["fund_id"], "2026-09-29", "1.2000")
    create_nav_history(client, fund["fund_id"], "2026-09-30", "1.2345")

    response = client.get("/api/v1/nav-history")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["total"] == 2
    assert body["data"]["items"][0]["nav_date"] == "2026-09-30"
    assert body["data"]["items"][0]["fund_name"] == "净值列表基金"
    assert body["data"]["items"][0]["fund_code"] == "NAVLIST01"
    assert body["data"]["items"][0]["nav"] == 1.2345

    response = client.get(f"/api/v1/nav-history?fund_id={fund['fund_id']}")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["total"] == 2
    assert body["data"]["items"][0]["fund_code"] == "NAVLIST01"


def test_list_nav_history_filter_by_date_range(client):
    fund = create_fund(client, name="区间筛选基金", fund_code="NAVLIST06")
    create_nav_history(client, fund["fund_id"], "2026-08-31", "1.1000")
    create_nav_history(client, fund["fund_id"], "2026-09-15", "1.2000")
    create_nav_history(client, fund["fund_id"], "2026-09-30", "1.3000")

    response = client.get("/api/v1/nav-history?date_from=2026-09-01&date_to=2026-09-30")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["total"] == 2
    assert [item["nav_date"] for item in body["data"]["items"]] == ["2026-09-30", "2026-09-15"]


def test_list_nav_history_nav_date_with_over_date_range(client):
    fund = create_fund(client, name="优先级基金", fund_code="NAVLIST07")
    create_nav_history(client, fund["fund_id"], "2026-09-15", "1.2000")
    create_nav_history(client, fund["fund_id"], "2026-09-30", "1.3000")

    url = "/api/v1/nav-history?nav_date=2026-09-15&date_from=2026-09-20&date_to=2026-09-30"
    response = client.get(url)
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["nav_date"] == "2026-09-15"


def test_list_nav_history_rejects_reversed_date_range(client):
    response = client.get("/api/v1/nav-history?date_from=2026-09-30&date_to=2016-09-01")
    body = response.get_json()

    assert response.status_code == 400
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["field"] == "date_from"


def test_list_nav_history_returns_empty_when_page_out_of_range(client):
    fund = create_fund(client, name="翻页基金", fund_code="NAVLIST08")
    create_nav_history(client, fund["fund_id"], "2026-09-29", "1.1000")
    create_nav_history(client, fund["fund_id"], "2026-09-30", "1.2000")

    response = client.get("/api/v1/nav-history?page=99&page_size=20")
    body = response.get_json()

    assert response.status_code == 200
    assert body["data"]["items"] == []
    assert body["data"]["total"] == 2
    assert body["data"]["page"] == 99
    assert body["data"]["page_size"] == 20


def test_list_nav_history_rejects_invalid_params(client):
    queries = [
        "page=0",
        "page_size=0",
        "page_size=101",
        "page=abc",
        "fund_id=abc",
        "fund_id=0",
        "nav_date=2026/09/30",
        "date_from=bad-date",
    ]

    for query in queries:
        response = client.get(f"/api/v1/nav-history?{query}")
        body = response.get_json()

        assert response.status_code == 400, f"参数 {query} 应该被拒绝"
        assert body["code"] == "VALIDATION_ERROR", f"参数 {query} 错误码不对"
