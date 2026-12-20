#!/usr/bin/env python3
"""Phase 3: authored synthetic SNS/X screen fixtures (24 layouts) -> headless Edge screenshots + authored labels.

These are SYNTHETIC (hand-authored HTML templates, fictional accounts/text, no real users) clearly separated from
real captures. They provide exact region labels (author/handle/body/timestamp/engagement/quoted-post/ads/comments)
for measuring OCR layout heuristics where real labeled X screens cannot be collected without login/scraping.

Outputs: <SWEB_DATA>/synthetic/<id>.png (ephemeral), data/synthetic_sns_manifest.json (labels + hashes)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
EDGE = os.environ.get("SWEB_EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

LANGS = {
    "ja": {"dir": "ltr", "ad": "プロモーション", "reply": "返信", "repost": "リポスト", "like": "いいね", "views": "表示",
           "search": "検索", "post": "ポスト", "follow": "フォローする", "promoted_by": "提供"},
    "en": {"dir": "ltr", "ad": "Promoted", "reply": "Reply", "repost": "Repost", "like": "Like", "views": "Views",
           "search": "Search", "post": "Post", "follow": "Follow", "promoted_by": "Promoted by"},
    "zh-Hans": {"dir": "ltr", "ad": "推广", "reply": "回复", "repost": "转发", "like": "赞", "views": "查看",
                "search": "搜索", "post": "发布", "follow": "关注", "promoted_by": "推广方"},
    "zh-Hant": {"dir": "ltr", "ad": "推廣", "reply": "回覆", "repost": "轉發", "like": "喜歡", "views": "次查看",
                "search": "搜尋", "post": "發佈", "follow": "追蹤", "promoted_by": "推廣者"},
}

AUTHORS = {
    "ja": [("ゆずき", "@yuzuki_daily"), ("たかし", "@takashi_note"), ("みお", "@mio_cafe")],
    "en": [("Casey Rivera", "@casey_reads"), ("Jordan Lee", "@jordan_tech"), ("Riley Park", "@riley_cooks")],
    "zh-Hans": [("小林", "@xiaolin_dev"), ("阿杰", "@ajie_food"), ("思雨", "@siyu_notes")],
    "zh-Hant": [("小婷", "@xiaoting_tw"), ("阿宏", "@ahong_news"), ("怡君", "@yijun_travel")],
}

POSTS = {
    "ja": [
        "新幹線の車内でノートPC開いてたら、隣の人が「それ、席まで届きますか？」って。届きません。",
        "今日のランチは駅前の定食屋。焼き魚が思ったより大きくて、ご飯のおかわりを遠慮した。",
        "pythonのfor文、内包表記にしたら読みにくくなったので元に戻した。正解はたぶんこれ。",
        "週末に京都へ行く予定だけど天気予報が雨。傘を持っていくか迷っている。",
    ],
    "en": [
        "The Wikipedia rabbit hole started with trains and ended with a list of obsolete units of measurement.",
        "Tried a new recipe tonight: lemon garlic pasta. Simpler than expected and the leftovers are already gone.",
        "Hot take: a good README saves more time than a clever abstraction. Ask me how I learned this.",
        "The museum was crowded but the special exhibit was worth the wait. Photos do not capture the scale.",
    ],
    "zh-Hans": [
        "今天的地铁上有人在看编程教程，我瞄了一眼发现居然是我收藏夹里的那一集。",
        "周末去爬山，山顶的风很大，但是云海真的很好看，下次想早点出发看日出。",
        "试了一下新的菜谱：番茄牛腩。炖的时间久了点，但味道比想象中好。",
        "刚读完一篇关于城市绿化的报道，数据很多，结论却很简单：树多一点，夏天好过一点。",
    ],
    "zh-Hant": [
        "今天在咖啡廳讀書，隔壁桌的貓一直盯著我的蛋糕看。我最後分了一小口給牠。",
        "新聞說下週會降溫，剛好把冬天的大衣拿出來整理，口袋裡還找到去年的發票。",
        "第一次自己做麵包，外皮有點硬，但是切開的時候香味還是讓人很開心。",
        "捷運上看到有人在讀旅行指南，想起去年去台南那幾天，每天都吃得好飽。",
    ],
}

SCENES = ["simple_post", "quote_post", "reply_thread", "promoted_ad", "link_card", "near_duplicate"]
TOTAL = 24  # 6 scenes x 4 languages


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def build_scene(lang: str, scene: str, idx: int):
    L = LANGS[lang]
    A = AUTHORS[lang]
    body = POSTS[lang][((idx + 3) % len(POSTS[lang])) if scene == "near_duplicate" else (idx % len(POSTS[lang]))]
    (an, ah) = A[idx % len(A)]
    (bn, bh) = A[(idx + 1) % len(A)]
    (cn, ch) = A[(idx + 2) % len(A)]
    ts = ["3分", "3m", "2小时", "2小時"][["ja", "en", "zh-Hans", "zh-Hant"].index(lang)]
    head = (f'<div class="topbar"><span class="logo">𝕏</span><div class="tab">{L["post"]}</div>'
            f'<div class="search">{L["search"]}</div></div>')
    labels = {"scene": scene, "lang": lang, "author": {"name": an, "handle": ah}, "body": body,
              "quoted": None, "ad": False, "comments": [], "timestamp": ts}
    parts = []
    if scene == "simple_post":
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(an)}</span> <span class="handle">{esc(ah)}</span> · <span class="time">{ts}</span></div>'
                     f'<div class="body" data-role="body">{esc(body)}</div>'
                     f'<div class="actions"><span>{L["reply"]} 12</span><span>{L["repost"]} 34</span><span>{L["like"]} 210</span><span>{L["views"]} 8,400</span></div></div></div>')
    elif scene == "quote_post":
        qbody = POSTS[lang][(idx + 1) % len(POSTS[lang])]
        labels["quoted"] = {"author": {"name": bn, "handle": bh}, "body": qbody}
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(an)}</span> <span class="handle">{esc(ah)}</span> · <span class="time">{ts}</span></div>'
                     f'<div class="body" data-role="body">{esc(body)}</div>'
                     f'<div class="quoted" data-role="quoted"><div class="meta"><span class="name">{esc(bn)}</span> <span class="handle">{esc(bh)}</span></div>'
                     f'<div class="body">{esc(qbody)}</div></div>'
                     f'<div class="actions"><span>{L["reply"]} 5</span><span>{L["repost"]} 9</span><span>{L["like"]} 88</span></div></div></div>')
    elif scene == "reply_thread":
        c1 = f'{"なるほど、それは知らなかった。" if lang == "ja" else ("Fair point, I had not thought of that." if lang == "en" else ("原来如此，我之前没想到。" if lang == "zh-Hans" else "原來如此，我之前沒想到。"))}'
        c2 = f'{"自分も同じこと思ってた。" if lang == "ja" else ("Same here, I was thinking the same thing." if lang == "en" else ("我也是这么想的。" if lang == "zh-Hans" else "我也是這麼想的。"))}'
        labels["comments"] = [{"author": {"name": bn, "handle": bh}, "body": c1}, {"author": {"name": cn, "handle": ch}, "body": c2}]
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(an)}</span> <span class="handle">{esc(ah)}</span> · <span class="time">{ts}</span></div>'
                     f'<div class="body" data-role="body">{esc(body)}</div>'
                     f'<div class="actions"><span>{L["reply"]} 2</span><span>{L["repost"]} 1</span><span>{L["like"]} 15</span></div></div></div>'
                     f'<div class="reply" data-role="comment"><div class="avatar sm"></div><div class="pcol"><div class="meta"><span class="name">{esc(bn)}</span> <span class="handle">{esc(bh)}</span></div><div class="body">{esc(c1)}</div></div></div>'
                     f'<div class="reply" data-role="comment"><div class="avatar sm"></div><div class="pcol"><div class="meta"><span class="name">{esc(cn)}</span> <span class="handle">{esc(ch)}</span></div><div class="body">{esc(c2)}</div></div></div>')
    elif scene == "promoted_ad":
        labels["ad"] = True
        parts.append(f'<div class="post promoted" data-role="ad"><div class="adlabel">{L["ad"]} · {L["promoted_by"]} {esc(bn)}</div>'
                     f'<div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(bn)}</span> <span class="handle">{esc(bh)}</span></div>'
                     f'<div class="body" data-role="body">{esc(POSTS[lang][(idx + 2) % len(POSTS[lang])])}</div>'
                     f'<div class="adimg">AD</div>'
                     f'<div class="actions"><span>{L["reply"]} 1</span><span>{L["repost"]} 2</span><span>{L["like"]} 7</span></div></div></div>')
    elif scene == "link_card":
        cbody = POSTS[lang][(idx + 3) % len(POSTS[lang])]
        labels["card"] = {"title": cbody[:26], "site": "example-news.org"}
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(an)}</span> <span class="handle">{esc(ah)}</span> · <span class="time">{ts}</span></div>'
                     f'<div class="body" data-role="body">{esc(body)}</div>'
                     f'<div class="card" data-role="card"><div class="cardimg"></div><div class="cardtxt"><div class="site">example-news.org</div><div class="cardtitle">{esc(cbody[:26])}</div></div></div>'
                     f'<div class="actions"><span>{L["reply"]} 4</span><span>{L["repost"]} 6</span><span>{L["like"]} 41</span></div></div></div>')
    else:  # near_duplicate (same body as simple_post of same lang, different author)
        labels["duplicate_group"] = f"{lang}_dup_group_{idx % 2}"
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol">'
                     f'<div class="meta"><span class="name">{esc(bn)}</span> <span class="handle">{esc(bh)}</span> · <span class="time">{ts}</span></div>'
                     f'<div class="body" data-role="body">{esc(body)}</div>'
                     f'<div class="actions"><span>{L["reply"]} 0</span><span>{L["repost"]} 3</span><span>{L["like"]} 9</span></div></div></div>')
    sub = f'<div class="sub">{L["reply"]} · {L["post"]}</div>'
    html = f"""<!doctype html><html lang="{lang}" dir="{L['dir']}"><head><meta charset="utf-8">
<style>
body{{margin:0;background:#fff;font-family:'Yu Gothic UI','Meiryo','Microsoft YaHei','PMingLiU',Arial,sans-serif;color:#0f1419}}
.topbar{{display:flex;align-items:center;gap:14px;padding:14px 16px;border-bottom:1px solid #eff3f4;position:sticky;top:0;background:#fff}}
.logo{{font-size:24px;font-weight:700}} .tab{{font-weight:700;font-size:17px}} .search{{margin-left:auto;background:#eff3f4;border-radius:18px;padding:8px 18px;color:#536471;font-size:14px}}
.post,.reply,.promoted{{display:flex;gap:10px;padding:14px 16px;border-bottom:1px solid #eff3f4}}
.reply{{margin-left:26px;padding-left:24px;border-left:2px solid #eff3f4}}
.avatar{{width:40px;height:40px;border-radius:50%;background:#cfd9de;flex:none}} .avatar.sm{{width:28px;height:28px}}
.pcol{{flex:1;min-width:0}} .meta{{font-size:14px;margin-bottom:4px}}
.name{{font-weight:700}} .handle,.time{{color:#536471;font-size:13px}}
.body{{font-size:16px;line-height:1.45;margin:6px 0 10px;white-space:pre-wrap}}
.actions{{display:flex;gap:22px;color:#536471;font-size:13px;margin-top:6px}}
.quoted{{border:1px solid #cfd9de;border-radius:14px;padding:10px 12px;margin:8px 0 10px}}
.card{{border:1px solid #cfd9de;border-radius:14px;overflow:hidden;margin:8px 0 10px;display:flex;gap:10px}}
.cardimg{{width:96px;height:72px;background:#cfd9de;flex:none}} .cardtxt{{padding:8px 6px}} .site{{color:#536471;font-size:12px}} .cardtitle{{font-size:14px;font-weight:600}}
.adlabel{{font-size:12px;color:#536471;padding:0 16px;margin-top:8px}} .adimg{{height:120px;background:#e8eef1;border-radius:14px;display:flex;align-items:center;justify-content:center;font-weight:700;color:#536471;margin:8px 0}}
.sub{{padding:10px 16px;color:#536471;font-size:13px;border-bottom:1px solid #eff3f4}}
</style></head><body>{head}{sub}{''.join(parts)}</body></html>"""
    return html, labels


def run_edge(url: str, png: Path, timeout: int = 25):
    prof = Path(tempfile.gettempdir()) / f"sweb_edge_{uuid.uuid4().hex[:8]}"
    prof.mkdir(parents=True, exist_ok=True)
    cmd = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--disable-extensions",
           "--disable-background-networking", f"--user-data-dir={prof}", "--window-size=412,915",
           "--force-device-scale-factor=2", "--virtual-time-budget=1500", f"--screenshot={png}", url]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


def main():
    syn_dir = DATA_TMP / "synthetic"
    syn_dir.mkdir(parents=True, exist_ok=True)
    items = []
    i = 0
    for lang in LANGS:
        for scene in SCENES:
            i += 1
            sid = f"syn_{lang.replace('-', '')}_{scene}_{i:02d}"
            html, labels = build_scene(lang, scene, i)
            hp = syn_dir / f"{sid}.html"
            hp.write_text(html, encoding="utf-8")
            png = syn_dir / f"{sid}.png"
            run_edge(hp.as_uri(), png)
            ok = png.exists() and png.stat().st_size > 3000
            items.append({"id": sid, "synthetic": True, "authored_labels": labels, "html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
                          "screenshot_ok": ok, "screenshot_bytes": png.stat().st_size if png.exists() else 0,
                          "screenshot_sha256": hashlib.sha256(png.read_bytes()).hexdigest() if png.exists() else None,
                          "screenshot_path_ephemeral": str(png) if png.exists() else None})
            print(f"[syn] {sid} ok={ok} bytes={items[-1]['screenshot_bytes']}", flush=True)
    out = {"schema": "engawa-sweb-synthetic-sns-v1", "created_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "disclaimer": "SYNTHETIC hand-authored HTML screens with fictional accounts; labels are authored (not human GT, not real SNS data). Not counted as real captures.",
           "n_screens": len(items), "n_ok": sum(1 for x in items if x["screenshot_ok"]), "items": items}
    (ROOT / "data" / "synthetic_sns_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("WROTE synthetic manifest", len(items), "ok", out["n_ok"], flush=True)


if __name__ == "__main__":
    main()
