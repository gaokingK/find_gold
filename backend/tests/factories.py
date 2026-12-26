def create_blogger(client, name="测试博主"):
    response = client.post(
        "/api/v1/bloggers",
        json={
            "name": name,
            "sector": "成长股",
            "observe_start_date": "2020-01-01"
        }
    )

    body = response.get_json()

    if response.status_code != 200:
        print("\n" + "🚨"*20)
        print(f"❌ 创建博主失败！")
        print(f"发送的参数: {name}")
        print(f"返回的状态码: {response.status_code}")
        print(f"后端真实返回内容: {body}")
        print("🚨"*20 + "\n")
    
    assert response.status_code == 200
    assert body["code"] == 0

    return body["data"]

def create_fund(client, name="测试基金", fund_code="TEST001"):
    response = client.post(
        "/api/v1/funds",
        json={
            "name":name,
            "fund_code": fund_code
        }
    )
    body = response.get_json()

    assert response.status_code == 200
    assert body["code"] == 0

    return body["data"]


def create_initial_position(
        client,
        blogger_id,
        fund_id,
        shares=12000,
        cost_amount=15600,
        record_date="2020-01-01"
):
    response = client.post(
        "/api/v1/initial-positions",
        json={
            "blogger_id": blogger_id,
            "fund_id": fund_id,
            "shares": shares,
            "cost_amount": cost_amount,
            "record_date": record_date
        }
    )
    body = response.get_json()

    assert response.status_code == 200
    assert body["code"] == 0

    return body["data"]


def create_operation(
        client,
        blogger_id,
        fund_id,
        operation_type="buy",
        operation_date="2020-01-02",
        shares=100,
        amount=1300,
        remark=None
):
    payload = {
        "blogger_id": blogger_id,
        "fund_id": fund_id,
        "operation_type": operation_type,
        "operation_date": operation_date,
        "amount": amount
    }

    if operation_type == "dividend_cash": 
        shares = None

    if shares is not None:
        payload["shares"] = shares

    if remark is not None:
        payload["remark"] = remark

    response = client.post("/api/v1/operations", json=payload)
    body = response.get_json()

    if response.status_code != 200:
        print("\n" + "="*50)
        print("🚨 发现 API 请求失败！")
        print(f"发送的 payload: {payload}")
        print(f"后端返回的状态码: {response.status_code}")
        print(f"后端返回的具体内容: {body}")
        print("="*50 + "\n")

    assert response.status_code == 200
    assert body["code"] == 0

    return body["data"]


def create_nav_history(client, fund_id, nav_date, nav="1.2345"):
    response = client.post(
        "/api/v1/nav-history",
        json={"fund_id": fund_id, "nav_date": nav_date, "nav": nav}
    )
    body = response.get_json()

    assert response.status_code == 200
    assert body["code"] == 0

    return body["data"]