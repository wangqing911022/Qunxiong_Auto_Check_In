import contextlib
import io
import json
import pathlib
import sys
import unittest
from unittest import mock

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import checkIn_Qunxiong as qx  # noqa: E402


ACCOUNT = {
    "uid": "96812221",
    "user_name": "Omc1dQBOU08WUzEAMAAzADMAMgA=",
    "st": "AQAAAL08xQUAAAAAAAAAAL4kXB6qqIVU2JwPmhvUBE6bqing9oy1vBJvyWqzODNjHV*XZVnlRPbYBt1tAlOO8TO9Qhl/TJeA9MEc4MRQoaYzvUIZf0yXgPTBHODEUKGmre7Bw*oPYBaq1lmfTTpucjO9Qhl/TJeA9MEc4MRQoaY=",
    "srv_id": "30010",
    "user": "测试账号",
}


def gift_payload(content_code=1, message="恭喜获得", amount=20, name="达人虎符"):
    content = {"code": content_code, "message": message}
    if content_code == 1:
        content["data"] = [
            {"Amount": amount, "AwardId": 242944, "AwardName": name}
        ]
    else:
        content["data"] = None
    return {"code": 0, "msg": "成功", "content": content}


def sign_payload(
    today=15,
    count=14,
    month_days=31,
    signed_days=None,
    l14=None,
    l28=None,
    kc=2,
):
    if signed_days is None:
        signed_days = range(1, today)
    model = {"l14": l14, "l28": l28}
    signed_set = set(signed_days)
    for day in range(1, 32):
        model[f"d{day}"] = 1 if day in signed_set else None
    return {
        "Code": 0,
        "Obj": {
            "KC": kc,
            "Count": count,
            "Today": today,
            "MonthDaysCount": month_days,
            "SignModel": [model],
            "AwardModel": [],
        },
    }


class FakeResponse:
    def __init__(self, payload=None, status_code=200, json_error=None):
        self.payload = payload
        self.status_code = status_code
        self.json_error = json_error
        self.text = json.dumps(payload) if payload is not None else ""

    def raise_for_status(self):
        if self.status_code >= 400:
            exc = requests.HTTPError(f"HTTP {self.status_code}")
            exc.response = self
            raise exc

    def json(self):
        if self.json_error is not None:
            raise self.json_error
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        if not self.responses:
            raise AssertionError(f"Unexpected request: {url} {params}")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def paths(self):
        return [url.rsplit("/", 1)[-1] for url, _ in self.calls]


class ConfigTests(unittest.TestCase):
    def test_split_entries_newline_and_ampersand(self):
        raw = "user=a; uid=1; && user=b; uid=2;\r\n user=c; uid=3; \n\n"
        entries = qx.split_account_entries(raw)
        self.assertEqual(len(entries), 3)
        self.assertTrue(entries[0].startswith("user=a"))
        self.assertTrue(entries[1].startswith("user=b"))
        self.assertTrue(entries[2].startswith("user=c"))

    def test_split_entries_rejects_empty(self):
        for value in (None, "", "   ", "\n && \n"):
            with self.assertRaises(qx.ConfigError):
                qx.split_account_entries(value)

    def test_parse_account_aliases_and_defaults(self):
        entry = (
            "userid=123; base64st=tok=with=equals; unicodebase64username=abc%3D; "
            "url=ignored"
        )
        account = qx.parse_account(entry, 2)
        self.assertEqual(account["uid"], "123")
        self.assertEqual(account["st"], "tok=with=equals")
        self.assertEqual(account["user_name"], "abc%3D")
        self.assertEqual(account["srv_id"], qx.DEFAULT_SRV_ID)
        self.assertEqual(account["user"], "账号2")

    def test_parse_account_keeps_explicit_fields(self):
        account = qx.parse_account(
            "user=张三; srv_id=12345; uid=1; userName=abc; st=xyz;", 1
        )
        self.assertEqual(account["user"], "张三")
        self.assertEqual(account["srv_id"], "12345")
        self.assertEqual(account["uid"], "1")
        self.assertEqual(account["user_name"], "abc")
        self.assertEqual(account["st"], "xyz")

    def test_parse_account_missing_fields(self):
        with self.assertRaises(qx.ConfigError) as ctx:
            qx.parse_account("user=test; uid=1;", 3)
        message = str(ctx.exception)
        self.assertIn("第 3 个账号", message)
        self.assertIn("userName", message)
        self.assertIn("st", message)
        self.assertNotIn("uid,", message)

    def test_parse_account_invalid_field(self):
        with self.assertRaises(qx.ConfigError):
            qx.parse_account("uid=1; broken; st=x; userName=y", 1)

    def test_parse_account_login_credentials_without_token(self):
        account = qx.parse_account("account=testuser; password=abc123;", 1)
        self.assertEqual(account["account"], "testuser")
        self.assertEqual(account["password"], "abc123")
        self.assertEqual(account["srv_id"], qx.DEFAULT_SRV_ID)
        self.assertEqual(account["user"], "账号1")
        self.assertNotIn("uid", account)

    def test_parse_account_login_aliases(self):
        account = qx.parse_account(
            "accountKey=testuser; passWordKey=abc123; srv_id=12345;", 1
        )
        self.assertEqual(account["account"], "testuser")
        self.assertEqual(account["password"], "abc123")
        self.assertEqual(account["srv_id"], "12345")

    def test_parse_account_login_requires_both(self):
        with self.assertRaises(qx.ConfigError) as ctx:
            qx.parse_account("account=testuser;", 1)
        self.assertIn("account 与 password", str(ctx.exception))


class GiftTests(unittest.TestCase):
    def test_claim_gift_success(self):
        session = FakeSession([FakeResponse(gift_payload())])
        client = qx.QXBox(ACCOUNT, session=session)
        line = client.claim_daily_gift()
        self.assertIn("领取成功", line)
        self.assertIn("达人虎符 x20", line)
        url, params = session.calls[0]
        self.assertEqual(url, qx.API_URL)
        self.assertEqual(params["command"], "dailyhb")
        self.assertEqual(params["uid"], ACCOUNT["uid"])
        self.assertEqual(params["userName"], ACCOUNT["user_name"])
        self.assertEqual(params["ST"], ACCOUNT["st"])
        self.assertEqual(params["srv_id"], ACCOUNT["srv_id"])

    def test_claim_gift_already_claimed(self):
        session = FakeSession([FakeResponse(gift_payload(-1, "已经领取"))])
        line = qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("今日已领取", line)

    def test_claim_gift_auth_failure_does_not_leak_secret(self):
        payload = {"code": 1100, "msg": "验证失败", "content": None}
        session = FakeSession([FakeResponse(payload)])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        message = str(ctx.exception)
        self.assertIn("验证失败", message)
        self.assertNotIn(ACCOUNT["st"], message)

    def test_claim_gift_unknown_content_code(self):
        session = FakeSession([FakeResponse(gift_payload(5, "系统繁忙"))])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("系统繁忙", str(ctx.exception))


class SignTests(unittest.TestCase):
    def test_sign_success_and_claim_15_day_award(self):
        session = FakeSession(
            [
                FakeResponse(sign_payload(today=15, count=14)),
                FakeResponse({"Code": 1}),
                FakeResponse(
                    sign_payload(
                        today=15,
                        count=15,
                        signed_days=range(1, 16),
                        kc=3,
                    )
                ),
                FakeResponse({"Code": 1}),
            ]
        )
        client = qx.QXBox(ACCOUNT, session=session)
        lines = client.sign_in()
        text = "\n".join(lines)
        self.assertIn("签到成功", text)
        self.assertIn("累计15天奖励", text)
        self.assertIn("50虎符", text)
        self.assertIn("剩余抽奖机会：3 次", text)
        self.assertEqual(
            session.paths(),
            ["GetUserSignData", "H5UserSign", "GetUserSignData", "H5SignAward"],
        )
        self.assertEqual(session.calls[3][1].get("type"), 1)
        for _, params in session.calls:
            self.assertEqual(params["srv_id"], ACCOUNT["srv_id"])
            self.assertEqual(params["st"], ACCOUNT["st"])

    def test_sign_already_signed_skips_submit(self):
        session = FakeSession(
            [
                FakeResponse(
                    sign_payload(
                        today=15,
                        count=15,
                        signed_days=range(1, 16),
                        l14=1,
                    )
                )
            ]
        )
        lines = qx.QXBox(ACCOUNT, session=session).sign_in()
        self.assertIn("今日已签到", "\n".join(lines))
        self.assertEqual(session.paths(), ["GetUserSignData"])

    def test_sign_full_month_claims_only_second_award(self):
        session = FakeSession(
            [
                FakeResponse(
                    sign_payload(
                        today=31,
                        count=31,
                        month_days=31,
                        signed_days=range(1, 32),
                        l14=1,
                        l28=None,
                    )
                ),
                FakeResponse({"Code": 1}),
            ]
        )
        lines = qx.QXBox(ACCOUNT, session=session).sign_in()
        text = "\n".join(lines)
        self.assertIn("全勤签到奖励", text)
        self.assertIn("100虎符", text)
        self.assertNotIn("累计15天奖励", text)
        self.assertEqual(session.paths(), ["GetUserSignData", "H5SignAward"])
        self.assertEqual(session.calls[1][1].get("type"), 2)

    def test_sign_duplicate_submit(self):
        session = FakeSession(
            [
                FakeResponse(sign_payload(today=15, count=14)),
                FakeResponse({"Code": -99}),
            ]
        )
        lines = qx.QXBox(ACCOUNT, session=session).sign_in()
        self.assertIn("重复提交", "\n".join(lines))
        self.assertEqual(session.paths(), ["GetUserSignData", "H5UserSign"])

    def test_sign_auth_failure_does_not_leak_secret(self):
        session = FakeSession([FakeResponse({"Code": -9, "Msg": "身份验证失败"})])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).sign_in()
        message = str(ctx.exception)
        self.assertIn("身份验证失败", message)
        self.assertNotIn(ACCOUNT["st"], message)

    def test_sign_award_not_enough_days(self):
        session = FakeSession(
            [
                FakeResponse(sign_payload(today=15, count=15, signed_days=range(1, 16))),
                FakeResponse({"Code": -300}),
            ]
        )
        lines = qx.QXBox(ACCOUNT, session=session).sign_in()
        self.assertIn("签到天数不够", "\n".join(lines))

    def test_sign_award_busy_raises(self):
        session = FakeSession(
            [
                FakeResponse(sign_payload(today=15, count=15, signed_days=range(1, 16))),
                FakeResponse({"Code": -998}),
            ]
        )
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).sign_in()
        self.assertIn("系统繁忙", str(ctx.exception))


LOGIN_ACCOUNT = {
    "account": "testuser",
    "password": "secret-key",
    "srv_id": "30010",
    "user": "测试账号",
}


def login_payload(uid=12345, st="newst", user_name="newuname"):
    return {
        "code": 0,
        "ALToken": "ignored-token",
        "data": {
            "userid": uid,
            "base64st": st,
            "unicodebase64username": user_name,
        },
    }


class AutoLoginTests(unittest.TestCase):
    def test_refresh_login_updates_account_and_sends_expected_params(self):
        session = FakeSession([FakeResponse(login_payload())])
        account = dict(LOGIN_ACCOUNT)
        client = qx.QXBox(account, session=session)
        client.refresh_login()
        url, params = session.calls[0]
        self.assertEqual(url, qx.AUTO_LOGIN_URL)
        self.assertEqual(params["UserName"], "testuser")
        self.assertEqual(params["PassWord"], "secret-key")
        self.assertEqual(params["LoginMode"], "1")
        self.assertEqual(params["platformType"], "3")
        self.assertEqual(account["uid"], "12345")
        self.assertEqual(account["user_name"], "newuname")
        self.assertEqual(account["st"], "newst")

    def test_refresh_login_error_does_not_leak_credentials(self):
        session = FakeSession(
            [FakeResponse({"code": 2147483653, "message": "账号或密码错误"})]
        )
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(dict(LOGIN_ACCOUNT), session=session).refresh_login()
        message = str(ctx.exception)
        self.assertIn("账号或密码错误", message)
        self.assertNotIn("secret-key", message)
        self.assertNotIn("testuser", message)

    def test_refresh_login_incomplete_response(self):
        session = FakeSession([FakeResponse({"code": 0, "data": {"userid": 1}})])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(dict(LOGIN_ACCOUNT), session=session).refresh_login()
        self.assertIn("缺少必要字段", str(ctx.exception))

    def test_do_checkin_refreshes_login_before_tasks(self):
        session = FakeSession(
            [
                FakeResponse(login_payload()),
                FakeResponse(gift_payload()),
                FakeResponse(
                    sign_payload(
                        today=30,
                        count=30,
                        signed_days=range(1, 31),
                        l14=1,
                        l28=1,
                    )
                ),
            ]
        )
        account = dict(LOGIN_ACCOUNT)
        output, errors = qx.QXBox(account, session=session).do_checkin()
        self.assertEqual(errors, [])
        self.assertIn("自动登录：已获取最新登录态", output)
        self.assertIn("领取成功", output)
        self.assertEqual(session.calls[0][0], qx.AUTO_LOGIN_URL)
        gift_call = session.calls[1]
        self.assertEqual(gift_call[0], qx.API_URL)
        self.assertEqual(gift_call[1]["uid"], "12345")
        self.assertEqual(gift_call[1]["userName"], "newuname")
        self.assertEqual(gift_call[1]["ST"], "newst")
        self.assertEqual(session.calls[2][1]["st"], "newst")

    def test_do_checkin_autologin_failure_skips_tasks(self):
        session = FakeSession(
            [FakeResponse({"code": 2147483653, "message": "账号或密码错误"})]
        )
        output, errors = qx.QXBox(dict(LOGIN_ACCOUNT), session=session).do_checkin()
        self.assertEqual(len(errors), 1)
        self.assertIn("自动登录", errors[0])
        self.assertEqual(len(session.calls), 1)
        self.assertNotIn("secret-key", output)


class RetryTests(unittest.TestCase):
    @mock.patch("checkIn_Qunxiong.time.sleep", return_value=None)
    def test_retry_timeout_then_success(self, _sleep):
        session = FakeSession(
            [requests.Timeout("slow"), FakeResponse(gift_payload())]
        )
        line = qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("领取成功", line)
        self.assertEqual(len(session.calls), 2)

    @mock.patch("checkIn_Qunxiong.time.sleep", return_value=None)
    def test_retry_exhausted(self, _sleep):
        session = FakeSession(
            [
                requests.Timeout("slow"),
                requests.ConnectionError("down"),
                requests.Timeout("slow"),
            ]
        )
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("网络失败", str(ctx.exception))
        self.assertEqual(len(session.calls), 3)

    @mock.patch("checkIn_Qunxiong.time.sleep", return_value=None)
    def test_retry_5xx_then_success(self, _sleep):
        session = FakeSession(
            [FakeResponse(status_code=502), FakeResponse(gift_payload())]
        )
        line = qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("领取成功", line)
        self.assertEqual(len(session.calls), 2)

    def test_no_retry_on_4xx(self):
        session = FakeSession([FakeResponse(status_code=403)])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("HTTP 403", str(ctx.exception))
        self.assertEqual(len(session.calls), 1)

    def test_invalid_json(self):
        session = FakeSession([FakeResponse(json_error=ValueError("bad json"))])
        with self.assertRaises(qx.QXBoxAPIError) as ctx:
            qx.QXBox(ACCOUNT, session=session).claim_daily_gift()
        self.assertIn("无法解析", str(ctx.exception))


class FlowTests(unittest.TestCase):
    def test_do_checkin_isolates_gift_failure(self):
        client = qx.QXBox(ACCOUNT, session=FakeSession([]))
        with mock.patch.object(
            client, "claim_daily_gift", side_effect=qx.QXBoxAPIError("礼包接口异常")
        ), mock.patch.object(client, "sign_in", return_value=["✅ 每日签到：签到成功"]):
            output, errors = client.do_checkin()
        self.assertEqual(len(errors), 1)
        self.assertIn("专属礼包", errors[0])
        self.assertIn("礼包接口异常", output)
        self.assertIn("每日签到：签到成功", output)

    def test_main_multi_account_partial_failure(self):
        entries = (
            "user=甲; uid=1; userName=a; st=s1;\n"
            "user=乙; uid=2; userName=b; st=s2;"
        )

        class StubClient:
            def __init__(self, account):
                self.account = account

            def do_checkin(self):
                if self.account["user"] == "甲":
                    return "🎁 专属礼包：领取成功（达人虎符 x20）", []
                raise qx.QXBoxAPIError("接口异常")

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = qx.main(entries, qxbox_factory=StubClient)
        output = buffer.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("第 1 个账号（甲）", output)
        self.assertIn("第 2 个账号（乙）", output)
        self.assertIn("成功 1，失败 1", output)

    def test_main_invalid_config_returns_2(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = qx.main("   ")
        self.assertEqual(code, 2)
        self.assertIn("QXBOX_ACCOUNT", buffer.getvalue())

    def test_main_failure_output_has_no_secret(self):
        secret = "TOP_SECRET_TOKEN_VALUE"
        account = dict(ACCOUNT, st=secret)
        session = FakeSession(
            [
                FakeResponse({"code": 1100, "msg": "验证失败", "content": None}),
                FakeResponse({"Code": -9, "Msg": "身份验证失败"}),
            ]
        )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = qx.main(
                "user=test; uid=1; userName=a; st=" + secret + ";",
                qxbox_factory=lambda acc: qx.QXBox(acc, session=session),
            )
        output = buffer.getvalue()
        self.assertEqual(code, 1)
        self.assertNotIn(secret, output)
        self.assertIn("失败 1", output)
        self.assertEqual(account["st"], secret)


    def test_main_auto_login_failure_has_no_password(self):
        secret = "LOGIN_SECRET_KEY"
        session = FakeSession(
            [FakeResponse({"code": 2147483653, "message": "账号或密码错误"})]
        )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = qx.main(
                "account=testuser; password=" + secret + ";",
                qxbox_factory=lambda acc: qx.QXBox(acc, session=session),
            )
        output = buffer.getvalue()
        self.assertEqual(code, 1)
        self.assertNotIn(secret, output)
        self.assertIn("自动登录", output)


if __name__ == "__main__":
    unittest.main()
