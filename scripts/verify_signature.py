#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
验证一个 Claude 中转站是不是真·官方后端(防套壳/防降智第一招)。

原理:Claude 的 thinking 块带 Anthropic 服务端加密签名(signature 字段),
任何中转站都伪造不出来。把中转返回的 thinking 块原样重放回官方 /v1/messages,
官方若接受(不报签名错误),说明这段思考确实来自真 Anthropic 后端。

用法:
    export OFFICIAL_KEY="sk-ant-你的官方key"     # 只用来当"验章机"
    export RELAY_BASE="https://api.被测中转.com"
    export RELAY_KEY="sk-被测中转的key"
    python3 verify_signature.py

注意:签名只证明"上游是真 Anthropic",不精确到型号——挂 opus 卖 haiku 签名照样有效,
需要再配合差分能力题(见仓库 verify.md 第二招)。
"""
import json
import os
import sys
import urllib.request
import urllib.error

MODEL = os.environ.get("MODEL", "claude-opus-4-8")
OFFICIAL = "https://api.anthropic.com"


def post(base, key, payload, timeout=90):
    req = urllib.request.Request(
        base.rstrip("/") + "/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}


def main():
    official_key = os.environ.get("OFFICIAL_KEY")
    relay_base = os.environ.get("RELAY_BASE")
    relay_key = os.environ.get("RELAY_KEY")
    if not (official_key and relay_base and relay_key):
        print("请先设置 OFFICIAL_KEY / RELAY_BASE / RELAY_KEY 环境变量")
        sys.exit(1)

    # 1) 从被测中转站抓一个带 thinking 的回复
    #    新版 thinking 用 adaptive(旧的 {"type":"enabled"} 已被官方拒)
    ask = "简单推理一下:12 + 5 等于几?"
    relay_payload = {
        "model": MODEL,
        "max_tokens": 2000,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "high"},
        "messages": [{"role": "user", "content": ask}],
    }
    status, relay_resp = post(relay_base, relay_key, relay_payload)
    if status != 200:
        print(f"❌ 中转站请求失败 HTTP {status}: {str(relay_resp)[:120]}")
        sys.exit(2)

    blocks = relay_resp.get("content", [])
    thinking = next((b for b in blocks if b.get("type") == "thinking"), None)
    if not thinking:
        print("⚠️ 中转站这次没返回 thinking 块(只回了 text)。")
        print("   号池源常间歇性如此——多跑几次;若一直没有,思维签名探针必挂。")
        sys.exit(3)
    if not thinking.get("signature"):
        print("❌ thinking 块里没有 signature 字段,高度可疑(疑似伪造 thinking)。")
        sys.exit(4)

    # 2) 把 thinking 块原样重放回官方,让官方验签
    replay = {
        "model": MODEL,
        "max_tokens": 800,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "low"},
        "messages": [
            {"role": "user", "content": ask},
            {"role": "assistant", "content": [thinking]},
            {"role": "user", "content": "那再 + 1 呢?"},
        ],
    }
    status, resp = post(OFFICIAL, official_key, replay)
    if status == 200:
        print("✅ VALID —— 官方接受了这段思维签名,上游是真 Anthropic 后端。")
    else:
        err = json.dumps(resp.get("error", resp), ensure_ascii=False)[:160]
        print(f"❌ 签名无效/被拒 HTTP {status}: {err}")
        print("   这个 'opus' 很可能是套壳,别托付重要 key。")


if __name__ == "__main__":
    main()
