"""群雄盒子（QXBox）每日福利自动领取。

支持两项每日任务：
1. 每日福利「专属礼包」中的免费礼包（达人虎符 x20）。
2. 每日福利「每日签到」，以及满足条件时的累计 15 天 / 全勤签到奖励。

账号配置通过环境变量 ``QXBOX_ACCOUNT`` 提供，多个账号可用换行或 ``&&`` 分隔。
"""

from __future__ import annotations

import os
import random
import re
import sys
import time
from typing import Callable

import requests


API_URL = "http://api.qxhz.7fgame.com:8380/APPMobileQFInterface/"
AUTO_LOGIN_URL = "https://passport.7fgame.com/Handler/AppAutoLogin.ashx"
H5_SIGN_BASE_URL = "https://hd.7fgame.com/4018/H5Sign/"
DEFAULT_SRV_ID = "30010"

REQUIRED_FIELDS = ("uid", "user_name", "st")
LOGIN_FIELDS = ("account", "password")

REQUEST_HEADERS = {
    "user-agent": "Dart/2.18 (dart:io)",
    "Ver": "3.1.7",
    "OS": "android",
}

FIELD_ALIASES = {
    "uid": "uid",
    "userid": "uid",
    "user_id": "uid",
    "st": "st",
    "base64st": "st",
    "username": "user_name",
    "unicodebase64username": "user_name",
    "srv_id": "srv_id",
    "srvid": "srv_id",
    "user": "user",
    "account": "account",
    "accountkey": "account",
    "loginaccount": "account",
    "password": "password",
    "passwordkey": "password",
    "passkey": "password",
    "pwd": "password",
}

H5_SIGN_ERRORS = {
    -9: "身份验证失败（ST 可能已失效，请重新通过提取脚本获取）",
    -99: "今日已签到",
    -100: "通宝余额不足",
    -1001: "系统繁忙，请稍后再试",
    -998: "系统繁忙，请稍后再试",
}


class ConfigError(ValueError):
    """Raised when QXBOX_ACCOUNT is missing or malformed."""


class QXBoxAPIError(RuntimeError):
    """Raised when a QXBox API call cannot complete the requested action."""


def send(title: str, message: str) -> None:
    """Print a notification-compatible summary."""

    print(f"{title}:\n{message}")


def split_account_entries(raw_value: str | None) -> list[str]:
    """Split QXBOX_ACCOUNT into non-empty account entries."""

    if not raw_value or not raw_value.strip():
        raise ConfigError("未配置 QXBOX_ACCOUNT，或变量内容为空")

    entries = [entry.strip() for entry in re.split(r"\r?\n|&&", raw_value)]
    entries = [entry for entry in entries if entry]
    if not entries:
        raise ConfigError("QXBOX_ACCOUNT 中没有可用的账号配置")
    return entries


def parse_account(entry: str, index: int) -> dict[str, str]:
    """Parse and validate one account entry."""

    account: dict[str, str] = {}
    for field in entry.split(";"):
        field = field.strip()
        if not field:
            continue
        if "=" not in field:
            raise ConfigError(f"第 {index} 个账号存在无效字段：{field}")
        key, value = field.split("=", 1)
        key = key.strip().lower()
        if not key:
            raise ConfigError(f"第 {index} 个账号存在空字段名")
        canonical = FIELD_ALIASES.get(key)
        if canonical:
            account[canonical] = value.strip()

    has_login = bool(account.get("account") or account.get("password"))
    if has_login:
        if not account.get("account") or not account.get("password"):
            raise ConfigError(
                f"第 {index} 个账号需要同时提供 account 与 password（自动登录凭据）"
            )
    else:
        missing = [name for name in REQUIRED_FIELDS if not account.get(name)]
        if missing:
            display = {
                "uid": "uid",
                "user_name": "userName",
                "st": "st",
            }
            names = ", ".join(display[name] for name in missing)
            raise ConfigError(
                f"第 {index} 个账号缺少必要参数：{names}；"
                "或提供 account 与 password 以启用自动登录"
            )

    account.setdefault("srv_id", DEFAULT_SRV_ID)
    if not account["srv_id"]:
        account["srv_id"] = DEFAULT_SRV_ID
    if not account.get("user"):
        account["user"] = f"账号{index}"
    return account


class QXBox:
    """Small client for QXBox daily welfare endpoints."""

    def __init__(
        self,
        account: dict[str, str],
        session: requests.Session | None = None,
        timeout: int = 20,
    ) -> None:
        self.account = account
        if session is None:
            session = requests.Session()
            session.headers.update(REQUEST_HEADERS)
        self.session = session
        self.timeout = timeout

    @property
    def uid(self) -> str:
        return self.account["uid"]

    @property
    def user_name(self) -> str:
        return self.account["user_name"]

    @property
    def st(self) -> str:
        return self.account["st"]

    @property
    def srv_id(self) -> str:
        return self.account.get("srv_id") or DEFAULT_SRV_ID

    def _request_json(
        self,
        url: str,
        params: dict[str, str],
        stage: str,
        attempts: int = 3,
    ) -> dict:
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise QXBoxAPIError(f"{stage}返回格式异常")
                return payload
            except QXBoxAPIError:
                raise
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = exc
                print(
                    f"⚠️ {stage}第 {attempt}/{attempts} 次失败："
                    f"{type(exc).__name__}，耗时 {time.monotonic() - started:.1f}s"
                )
                if attempt == attempts:
                    break
                time.sleep(2 ** (attempt - 1) + random.uniform(0, 1))
            except requests.RequestException as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (429, 500, 502, 503, 504) and attempt < attempts:
                    time.sleep(2 ** (attempt - 1) + random.uniform(0, 1))
                    continue
                raise QXBoxAPIError(f"{stage}请求失败（HTTP {status or 'unknown'}）") from exc
            except ValueError as exc:
                raise QXBoxAPIError(f"{stage}返回了无法解析的数据") from exc
        raise QXBoxAPIError(f"{stage}网络失败（{type(last_error).__name__}）")

    def _h5_get(self, path: str, params: dict[str, object], stage: str) -> dict:
        query: dict[str, object] = {
            "srv_id": self.srv_id,
            "st": self.st,
            **params,
        }
        return self._request_json(H5_SIGN_BASE_URL + path, query, stage)

    @staticmethod
    def _h5_error_text(payload: dict, fallback: str) -> str:
        code = payload.get("Code", payload.get("code"))
        if code in H5_SIGN_ERRORS:
            return H5_SIGN_ERRORS[code]
        message = payload.get("Msg") or payload.get("msg")
        if message:
            return f"{message}（Code={code}）"
        if code is not None:
            return f"{fallback}（Code={code}）"
        return fallback

    def refresh_login(self) -> None:
        """Use the saved account credentials to obtain a fresh ST without captcha."""

        if not self.account.get("account") or not self.account.get("password"):
            raise ConfigError("缺少 account 或 password，无法自动登录")

        params = {
            "UserName": self.account["account"],
            "PassWord": self.account["password"],
            "LoginMode": "1",
            "platformType": "3",
        }
        payload = self._request_json(AUTO_LOGIN_URL, params, "自动登录")
        if payload.get("code") != 0:
            code = payload.get("code")
            message = payload.get("message") or payload.get("msg") or "接口返回错误"
            raise QXBoxAPIError(f"登录接口失败：{message}（code={code}）")

        data = payload.get("data")
        if not isinstance(data, dict):
            raise QXBoxAPIError("登录接口返回格式异常")

        uid = data.get("userid")
        user_name = data.get("unicodebase64username")
        st = data.get("base64st")
        if uid in (None, "") or not user_name or not st:
            raise QXBoxAPIError("登录接口返回缺少必要字段")

        self.account["uid"] = str(uid)
        self.account["user_name"] = str(user_name)
        self.account["st"] = str(st)

    def claim_daily_gift(self) -> str:
        """Claim the free gift in the 专属礼包 tab."""

        params = {
            "command": "dailyhb",
            "uid": self.uid,
            "userName": self.user_name,
            "srv_id": self.srv_id,
            "ST": self.st,
        }
        payload = self._request_json(API_URL, params, "领取专属礼包")
        if payload.get("code") != 0:
            code = payload.get("code")
            message = payload.get("msg") or payload.get("message") or "接口返回错误"
            if code == 1100 or "验证失败" in str(message):
                raise QXBoxAPIError(f"专属礼包领取失败：{message}（账号凭据可能已失效，请重新获取）")
            raise QXBoxAPIError(f"专属礼包领取失败：{message}（code={code}）")

        content = payload.get("content")
        if not isinstance(content, dict):
            raise QXBoxAPIError("专属礼包返回格式异常")

        code = content.get("code")
        message = content.get("message") or content.get("msg") or ""
        if code == 1:
            data = content.get("data")
            reward = "礼包"
            if isinstance(data, list) and data and isinstance(data[0], dict):
                item = data[0]
                name = str(item.get("AwardName") or "礼包")
                amount = item.get("Amount")
                reward = f"{name} x{amount}" if amount is not None else name
            return f"🎁 专属礼包：领取成功（{reward}）"
        if code == -1:
            return "🎁 专属礼包：今日已领取，跳过"
        raise QXBoxAPIError(f"专属礼包领取失败：{message or f'code={code}'}")

    def get_sign_data(self) -> dict:
        payload = self._h5_get("GetUserSignData", {}, "查询签到状态")
        if payload.get("Code") != 0:
            raise QXBoxAPIError(f"查询签到状态失败：{self._h5_error_text(payload, '查询失败')}")
        obj = payload.get("Obj")
        if not isinstance(obj, dict):
            raise QXBoxAPIError("签到状态返回格式异常")
        return obj

    def _claim_sign_award(self, award_type: int, label: str) -> str:
        payload = self._h5_get("H5SignAward", {"type": award_type}, f"领取{label}")
        code = payload.get("Code")
        if code == 1:
            reward = "50虎符" if award_type == 1 else "100虎符"
            return f"🎁 {label}：领取成功（{reward}）"
        if code in (-1, -200):
            return f"🎁 {label}：已领取，跳过"
        if code == -300:
            return f"🎁 {label}：签到天数不够，跳过"
        raise QXBoxAPIError(f"{label}领取失败：{self._h5_error_text(payload, '领取失败')}")

    def _claim_cumulative_awards(
        self, model: dict, count: int, month_days: int
    ) -> list[str]:
        lines: list[str] = []
        if count >= 15 and not model.get("l14"):
            lines.append(self._claim_sign_award(1, "累计15天奖励"))
        if count >= month_days and not model.get("l28"):
            lines.append(self._claim_sign_award(2, "全勤签到奖励"))
        return lines

    def sign_in(self) -> list[str]:
        """Complete today's sign-in and claim eligible cumulative awards."""

        data = self.get_sign_data()
        today = data.get("Today")
        count = int(data.get("Count") or 0)
        month_days = int(data.get("MonthDaysCount") or 31)
        models = data.get("SignModel") or []
        model = models[0] if models and isinstance(models[0], dict) else {}

        lines = [f"📅 每日签到：本月累计 {count} 天，今天 {today} 号"]
        signed_today = bool(model.get(f"d{today}"))
        if signed_today:
            lines.append("✅ 每日签到：今日已签到，跳过")
        else:
            payload = self._h5_get("H5UserSign", {}, "提交每日签到")
            code = payload.get("Code")
            if code == 1:
                lines.append("✅ 每日签到：签到成功")
                data = self.get_sign_data()
                today = data.get("Today", today)
                count = int(data.get("Count") or 0)
                month_days = int(data.get("MonthDaysCount") or month_days)
                models = data.get("SignModel") or []
                model = models[0] if models and isinstance(models[0], dict) else {}
            elif code == -99:
                lines.append("✅ 每日签到：今日已签到（重复提交）")
            else:
                raise QXBoxAPIError(
                    f"每日签到失败：{self._h5_error_text(payload, '提交签到失败')}"
                )

        lines.extend(self._claim_cumulative_awards(model, count, month_days))
        lottery_chances = data.get("KC")
        if lottery_chances is not None:
            lines.append(f"🎟️ 剩余抽奖机会：{lottery_chances} 次")
        return lines

    def do_checkin(self) -> tuple[str, list[str]]:
        """Run both daily tasks; one failing task does not block the other."""

        lines: list[str] = []
        errors: list[str] = []

        if self.account.get("account") and self.account.get("password"):
            try:
                self.refresh_login()
                lines.append("🔄 自动登录：已获取最新登录态")
            except (ConfigError, QXBoxAPIError, KeyError, TypeError, ValueError) as exc:
                message = f"自动登录：{exc}"
                lines.append(f"❌ {message}")
                return "\n".join(lines), [message]

        for label, task in (
            ("专属礼包", self.claim_daily_gift),
            ("每日签到", self.sign_in),
        ):
            try:
                result = task()
                if isinstance(result, list):
                    lines.extend(result)
                else:
                    lines.append(result)
            except (QXBoxAPIError, KeyError, TypeError, ValueError) as exc:
                errors.append(f"{label}：{exc}")
                lines.append(f"❌ {label}：{exc}")
            except Exception as exc:  # Keep the other daily task running.
                errors.append(f"{label}：未知错误 {type(exc).__name__}")
                lines.append(f"❌ {label}：未知错误 {type(exc).__name__}")

        return "\n".join(lines), errors


def main(
    account_value: str | None = None,
    qxbox_factory: Callable[[dict[str, str]], QXBox] | None = None,
) -> int:
    """Run every configured account and return a process-compatible exit code."""

    print("----------群雄盒子开始签到----------")
    if account_value is None:
        account_value = os.getenv("QXBOX_ACCOUNT") or os.getenv("COOKIE_QUNXIONG")
    factory = qxbox_factory or QXBox

    try:
        entries = split_account_entries(account_value)
    except ConfigError as exc:
        print(f"❌ {exc}")
        return 2

    print(f"✅ 检测到共 {len(entries)} 个群雄盒子账号\n")
    results: list[str] = []
    failures = 0

    for index, entry in enumerate(entries, start=1):
        heading = f"🙍🏻‍♂️ 第 {index} 个账号"
        try:
            account = parse_account(entry, index)
            heading = f"🙍🏻‍♂️ 第 {index} 个账号（{account['user']}）"
            output, errors = factory(account).do_checkin()
            if errors:
                failures += 1
            results.append(f"{heading}\n{output}")
        except (ConfigError, QXBoxAPIError, KeyError, TypeError, ValueError) as exc:
            failures += 1
            results.append(f"{heading}\n❌ {exc}")
        except Exception as exc:  # Keep later accounts running on unexpected errors.
            failures += 1
            results.append(f"{heading}\n❌ 未知错误：{type(exc).__name__}")

    summary = "\n\n".join(results)
    send("群雄盒子自动签到", summary)
    print(
        f"\n----------执行完毕：成功 {len(entries) - failures}，失败 {failures}----------"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
