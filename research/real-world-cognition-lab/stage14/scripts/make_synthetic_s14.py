#!/usr/bin/env python3
"""Stage 14: 20 NEW synthetic SNS/X layouts (5 unseen scene types x 4 languages) with authored labels.

New scene types (unseen relative to prior 24-screen lab): image_post, quote_reply, timeline_two, search_results, notification.
Fictional accounts/text; HTML rendered by headless Edge; raw PNGs stay ephemeral; manifest -> data/synthetic_s14_new_manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_synthetic_sns as M  # noqa: E402  (reuse run_edge, LANGS, AUTHORS, POSTS, esc)

S14_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))
SCENES = ["image_post", "quote_reply", "timeline_two", "search_results", "notification"]

EXTRA = {
    "ja": {"alt": "夕焼けの駅舎の写真", "notif": "があなたのポストにいいねしました", "mention": "があなたをメンションしました", "search": "検索結果", "quote_of": "引用"},
    "en": {"alt": "photo of a station at sunset", "notif": "liked your post", "mention": "mentioned you", "search": "Search results", "quote_of": "Quoted"},
    "zh-Hans": {"alt": "夕阳下的车站照片", "notif": "赞了你的帖子", "mention": "提到了你", "search": "搜索结果", "quote_of": "引用"},
    "zh-Hant": {"alt": "夕陽下的車站照片", "notif": "喜歡了你的貼文", "mention": "提到了你", "search": "搜尋結果", "quote_of": "引用"},
}

CSS = """body{margin:0;background:#fff;font-family:'Yu Gothic UI','Meiryo','Microsoft YaHei','PMingLiU',Arial,sans-serif;color:#0f1419}
.topbar{display:flex;align-items:center;gap:14px;padding:14px 16px;border-bottom:1px solid #eff3f4;background:#fff}
.logo{font-size:24px;font-weight:700}.tab{font-weight:700;font-size:17px}
.post,.reply,.promoted,.notif{display:flex;gap:10px;padding:14px 16px;border-bottom:1px solid #eff3f4}
.reply{margin-left:26px;padding-left:24px;border-left:2px solid #eff3f4}
.avatar{width:40px;height:40px;border-radius:50%;background:#cfd9de;flex:none}.avatar.sm{width:28px;height:28px}
.pcol{flex:1;min-width:0}.meta{font-size:14px;margin-bottom:4px}.name{font-weight:700}.handle,.time{color:#536471;font-size:13px}
.body{font-size:16px;line-height:1.45;margin:6px 0 10px;white-space:pre-wrap}
.actions{display:flex;gap:22px;color:#536471;font-size:13px;margin-top:6px}
.quoted{border:1px solid #cfd9de;border-radius:14px;padding:10px 12px;margin:8px 0 10px}
.imgph{height:150px;border-radius:14px;background:linear-gradient(135deg,#e8eef1,#cfd9de);display:flex;align-items:center;justify-content:center;color:#536471;font-size:13px;margin:8px 0}
.sub{padding:10px 16px;color:#536471;font-size:13px;border-bottom:1px solid #eff3f4}
.notif .ic{width:28px;height:28px;border-radius:50%;background:#1d9bf0;flex:none}"""


def build(lang: str, scene: str, idx: int):
    L = M.LANGS[lang]; E = EXTRA[lang]; A = M.AUTHORS[lang]; P = M.POSTS[lang]
    (an, ah) = A[idx % 3]; (bn, bh) = A[(idx + 1) % 3]; (cn, ch) = A[(idx + 2) % 3]
    body = P[idx % len(P)]; body2 = P[(idx + 1) % len(P)]; body3 = P[(idx + 2) % len(P)]
    head = f'<div class="topbar"><span class="logo">𝕏</span><div class="tab">{L["post"]}</div></div>'
    labels = {"scene": scene, "lang": lang, "author": {"name": an, "handle": ah}, "body": body, "quoted": None, "ad": False, "comments": [], "posts": [], "notifications": []}
    parts = []
    if scene == "image_post":
        labels["has_image"] = True; labels["image_alt"] = E["alt"]
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol"><div class="meta"><span class="name">{M.esc(an)}</span> <span class="handle">{M.esc(ah)}</span></div>'
                     f'<div class="body" data-role="body">{M.esc(body)}</div><div class="imgph">[IMG: {M.esc(E["alt"])}]</div>'
                     f'<div class="actions"><span>{L["reply"]} 7</span><span>{L["repost"]} 12</span><span>{L["like"]} 96</span></div></div></div>')
    elif scene == "quote_reply":
        qbody = P[(idx + 1) % len(P)]; labels["quoted"] = {"author": {"name": bn, "handle": bh}, "body": qbody}
        cbody = P[(idx + 2) % len(P)]; labels["comments"] = [{"author": {"name": cn, "handle": ch}, "body": cbody}]
        parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol"><div class="meta"><span class="name">{M.esc(an)}</span> <span class="handle">{M.esc(ah)}</span></div>'
                     f'<div class="body" data-role="body">{M.esc(body)}</div><div class="quoted"><div class="meta"><span class="name">{M.esc(bn)}</span> <span class="handle">{M.esc(bh)}</span></div><div class="body">{M.esc(qbody)}</div></div>'
                     f'<div class="actions"><span>{L["reply"]} 3</span><span>{L["repost"]} 4</span><span>{L["like"]} 21</span></div></div></div>'
                     f'<div class="reply"><div class="avatar sm"></div><div class="pcol"><div class="meta"><span class="name">{M.esc(cn)}</span> <span class="handle">{M.esc(ch)}</span></div><div class="body">{M.esc(cbody)}</div></div></div>')
    elif scene == "timeline_two":
        labels["posts"] = [{"author": {"name": an, "handle": ah}, "body": body}, {"author": {"name": bn, "handle": bh}, "body": body2}]
        for a, h, b, rep in ((an, ah, body, 14), (bn, bh, body2, 5)):
            parts.append(f'<div class="post"><div class="avatar"></div><div class="pcol"><div class="meta"><span class="name">{M.esc(a)}</span> <span class="handle">{M.esc(h)}</span></div>'
                         f'<div class="body">{M.esc(b)}</div><div class="actions"><span>{L["reply"]} 2</span><span>{L["repost"]} 1</span><span>{L["like"]} {rep}</span></div></div></div>')
    elif scene == "search_results":
        labels["posts"] = [{"author": {"name": an, "handle": ah}, "body": body}, {"author": {"name": bn, "handle": bh}, "body": body2}, {"author": {"name": cn, "handle": ch}, "body": body3}]
        parts.append(f'<div class="sub">{E["search"]}</div>')
        for a, h, b in ((an, ah, body), (bn, bh, body2), (cn, ch, body3)):
            parts.append(f'<div class="post"><div class="avatar sm"></div><div class="pcol"><div class="meta"><span class="name">{M.esc(a)}</span> <span class="handle">{M.esc(h)}</span></div>'
                         f'<div class="body">{M.esc(b)}</div><div class="actions"><span>{L["reply"]} 1</span><span>{L["repost"]} 2</span><span>{L["like"]} 11</span></div></div></div>')
    else:  # notification
        labels["notifications"] = [{"actor": {"name": an, "handle": ah}, "text": E["notif"]}, {"actor": {"name": bn, "handle": bh}, "text": E["mention"]}]
        for a, h, t in ((an, ah, E["notif"]), (bn, bh, E["mention"])):
            parts.append(f'<div class="notif"><div class="ic"></div><div class="pcol"><div class="body"><span class="name">{M.esc(a)}</span> <span class="handle">{M.esc(h)}</span> {M.esc(t)}</div></div></div>')
    html = f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{CSS}</style></head><body>{head}{"".join(parts)}</body></html>'
    return html, labels


def main():
    syn_dir = S14_DATA / "synthetic"; syn_dir.mkdir(parents=True, exist_ok=True)
    items = []
    i = 0
    for lang in M.LANGS:
        for scene in SCENES:
            i += 1
            sid = f"s14syn_{lang.replace('-', '')}_{scene}_{i:02d}"
            html, labels = build(lang, scene, i)
            hp = syn_dir / f"{sid}.html"; hp.write_text(html, encoding="utf-8")
            png = syn_dir / f"{sid}.png"
            M.run_edge(hp.as_uri(), png)
            ok = png.exists() and png.stat().st_size > 3000
            items.append({"id": sid, "synthetic": True, "new_stage14": True, "authored_labels": labels,
                          "html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(), "screenshot_ok": ok,
                          "screenshot_bytes": png.stat().st_size if png.exists() else 0,
                          "screenshot_sha256": hashlib.sha256(png.read_bytes()).hexdigest() if png.exists() else None,
                          "screenshot_path_ephemeral": str(png) if png.exists() else None})
            print(f"[s14syn] {sid} ok={ok} bytes={items[-1]['screenshot_bytes']}", flush=True)
    out = {"schema": "engawa-s14-synthetic-sns-v1", "created_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "disclaimer": "SYNTHETIC hand-authored HTML screens with fictional accounts and UNSEEN scene types (image_post, quote_reply, timeline_two, search_results, notification); labels are authored, not human GT, not real SNS data.",
           "n_screens": len(items), "n_ok": sum(1 for x in items if x["screenshot_ok"]), "items": items}
    (ROOT / "data" / "synthetic_s14_new_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE s14 synthetic", len(items), "ok", out["n_ok"], flush=True)


if __name__ == "__main__":
    main()
