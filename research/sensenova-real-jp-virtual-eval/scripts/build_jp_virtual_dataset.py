#!/usr/bin/env python3
"""Build realistic virtual Japanese screen dataset (600 frames) via Headless Edge HTML/CSS
plus real CC BY-SA 4.0 Japanese Wikipedia OOD evaluation set, and original English baseline set.

All images are written to --out (outside Git). Only lightweight manifests and contact sheets
are written under the research directory.
"""
from __future__ import annotations
import argparse, html as htmllib, json, math, random, subprocess, sys
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[3]
ORIG_SCRIPTS = REPO_ROOT / "research" / "sensenova-decision-distillation" / "scripts"
sys.path.insert(0, str(ORIG_SCRIPTS))
import sensenova_data as sd  # reuse exact 13 features, JavaFilterPort, CATS, SCENE_CLASSES

W, H = sd.W, sd.H
N_SOURCES = sd.N_SOURCES
FRAMES_PER_SOURCE = sd.FRAMES_PER_SOURCE
SEED_BASE = 20261226

JP_FONTS = [
    "'Yu Gothic UI', 'Meiryo', sans-serif",
    "'Meiryo', 'Yu Gothic', sans-serif",
    "'BIZ UDPGothic', 'Yu Gothic', sans-serif",
    "'BIZ UDPMincho', 'Yu Mincho', serif",
]

# Diverse Japanese content pools (completely synthetic, no private/real user data)
GAME_BOSSES = [
    "蒼炎の竜王ヴァルド", "黒鉄の守護者", "深淵の魔女セレネ", "雷光獣ガルド",
    "機甲巨人Mk-IV", "宵闇の剣聖", "氷結の女王", "砂嵐の巨神",
    "星喰らいの獣", "紅蓮の騎士団長", "古代兵器オメガ", "幻影の狐仙",
]
GAME_SKILLS = [
    "火炎斬り", "ガード", "回復魔法", "雷鳴撃", "回避ステップ", "奥義・蒼天",
    "毒消し", "防御結界", "連撃モード", "チャージ", "氷結弾", "全力投球",
]
GAME_DIALOGUES = [
    ("村長タケシ", "北の塔から不気味な光が見えた。日が暮れる前に灯台を調べてきてくれ。"),
    ("案内人ユイ", "この扉の先は強敵が待ち構えています。装備と回復薬の確認はお済みですか？"),
    ("鍛冶屋ケンジ", "希少な蒼鉱石が3つ揃えば、伝説の刃を打ち直すことができるぞ！"),
    ("旅商人ハル", "次の街までまだ距離がある。地図とランタンを補充していくと安心だよ。"),
    ("研究者レン", "古代の石板によれば、封印を解く鍵は『三つの鐘』を順に鳴らすことらしい。"),
    ("騎士アオイ", "味方の陣形が崩れている！今は無理に突っ込まず、一度立て直そう。"),
    ("猫の相棒", "あれ、さっきの宝箱の横に隠しスイッチがあった気がするニャ！"),
    ("謎の声", "お前が選んだその道が、本当に正しい結末へ続いていると思うか……？"),
]
VIDEO_TITLES = [
    "【実況】終盤ボス戦が熱すぎる！初見ノーダメ挑戦 #12",
    "【解説】10分でわかる最新モバイルAI軽量化と量子化の仕組み",
    "アニメ『星屑の縁側』第7話 同時視聴リアクション枠",
    "【検証】本当に強い編成はどっち？上位帯ランクマッチ分析",
    "雨の京都・夜の散歩 4K 環境音＆街並み記録",
    "【自作ゲーム開発】ドット絵とシェーダーで2.5D表現を作ってみた",
    "今週のテクノロジーニュースまとめ：端末内推論の進化",
    "料理初心者でも失敗しない！出汁から作る本格うどん講座",
]
VIDEO_CHANNELS = [
    "縁側ゲーム部", "てっく解説室", "深夜アニメ考察ch", "インディー制作ログ",
    "散歩と喫茶", "モバイル検証ラボ", "料理のメモ帳", "ゆっくり科学館",
]
VIDEO_SUBS = [
    "えっ、今の攻撃モーション、完全に予備動作あったよね！？",
    "ここから第二形態に入るから、HPの残りに注意してください。",
    "つまり、特徴量と小さい画像モデルを組み合わせるとかなり軽いんです。",
    "さっきの伏線、まさかこのセリフで回収されるとは思わなかった……",
    "ちょっと待って、左上のタイマーよく見たらあと5秒しかない！",
    "まずは下準備として、具材を均等な大きさに切り分けていきます。",
    "ここで一回落ち着いて、相手の次の動きを予測してみましょう。",
    "うわあああ！ギリギリで逆転したあああ！今の神回避すぎた！",
]
SNS_POSTS = [
    ("佐藤ミホ", "@miho_dev", "3分前", "モバイル上で動く画像判定モデル、思った以上に数値特徴との相性がいい。スクロール中の誤発火が劇的に減った気がする。", "24", "118", "7", "#AI #モバイル開発"),
    ("タカハシ", "@takahashi_gm", "12分前", "さっきのランクマ、残りHP12で逆転勝ちして叫んだｗｗｗ 最後まで諦めないの本当に大事だな。", "41", "312", "15", "#ゲーム #逆転"),
    ("読書メモbot", "@book_memo_jp", "28分前", "今日のメモ：推理小説の伏線は『違和感のある日常描写』に紛れ込ませると読み返したときに鳥肌が立つ。", "89", "450", "12", "#読書 #考察"),
    ("ユウキ＠アニメ", "@yuki_anime", "1時間前", "第7話のCパートで一気に話が動いた。先週の駅前のシーン、あれ完全にミスリードだったのか…！", "153", "920", "38", "#アニメ感想"),
    ("コーヒー研究", "@roast_log", "2時間前", "浅煎りのエチオピア、挽き目を少し細かくして92℃で蒸らしたら香りが一段と華やかになった。", "12", "84", "3", "#コーヒー"),
    ("インディー制作", "@indie_craft", "4時間前", "UIの余白とフォントサイズを2px調整しただけで、スマホ縦画面の読みやすさが別人レベルに改善した。", "67", "540", "19", "#UIUX #個人開発"),
]
ARTICLE_HEADS = [
    "端末内AIの軽量化技術：量子化と特徴量融合の実践",
    "現代のゲームUI設計における視認性と情報密度のバランス",
    "日本語OCRの課題：縦書き・低解像度字幕・フォント多様性",
    "縁側建築に見る日本の採光設計と季節変化の調和",
    "長時間配信における自動ハイライト検出と誤検知の抑制",
    "クラウドAPI費用を抑えるテキスト優先ルーティングの原理",
    "モバイル端末の省電力制御と熱スロットリング対策",
    "共同体験AIコンパニオンにおける『沈黙のタイミング』設計",
]
ARTICLE_PARAS = [
    "スマートフォン上で画面理解を行う場合、モデル容量・推論遅延・発熱・消費電力のすべてを限られた予算内に収める必要がある。単に巨大な視覚言語モデルを縮小するだけでは、スクロール中や画面の切り替わり時に誤発火が頻発し、かえってユーザー体験やAPIコストを悪化させる。",
    "近年の検証では、低解像度の輝度差分や動き補償残差、HSV色分布距離といった古典的・決定的特徴量と、小型の畳み込みニューラルネットワークを統合するハイブリッド構成が有望とされている。特に時間的な変化情報を取り込むことで、単一フレームの静止画判定では見抜けないパン操作を棄権できる点が大きい。",
    "また、文字情報が主体となるSNSタイムラインやニュース記事においては、毎回高コストな画像をクラウドへ送信するのではなく、OCRから得た差分テキストを優先的に送る「Text-First」戦略を組み合わせることで、理解品質を維持しつつ通信量と課金を大幅に抑えることが可能になる。",
    "一方で、合成データ上の高い評価指標がそのまま実環境で再現される保証はない。実際の日本語フォント、ダークモード、半透明の通知オーバーレイ、動画の圧縮ノイズや画面反射を含む多様なテストセットによる再検証が不可欠である。",
]
TOAST_MSGS = [
    ("新着メッセージ", "今日は何のゲームを遊ぶ予定ですか？"),
    ("電池残量", "残り20%です。省電力モードを確認してください"),
    ("アップデート完了", "アプリが最新バージョンに更新されました"),
    ("通知", "ライブ配信がまもなく開始されます"),
]


def _jp_pil_font(size: int, bold: bool = False):
    cands = (
        ["C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/BIZ-UDGothicB.ttc"]
        if bold else
        ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothR.ttc", "C:/Windows/Fonts/BIZ-UDGothicR.ttc"]
    )
    for p in cands:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _base_style(font_family: str) -> str:
    return f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 640px; height: 360px; overflow: hidden; font-family: {font_family}; }}
    """


def _toast_html(rng: random.Random) -> str:
    if rng.random() > 0.25:
        return ""
    title, msg = rng.choice(TOAST_MSGS)
    top = rng.randint(6, 18)
    return f"""
    <div style="position:fixed; top:{top}px; left:50%; transform:translateX(-50%); width:360px;
      background:rgba(28,32,40,0.88); color:#fff; border-radius:12px; padding:6px 12px;
      font-size:11px; box-shadow:0 4px 12px rgba(0,0,0,0.35); border:1px solid rgba(255,255,255,0.16);
      z-index:999; display:flex; align-items:center; gap:8px;">
      <span style="width:8px;height:8px;border-radius:50%;background:#5bc0ff;flex-shrink:0;"></span>
      <div><b>{htmllib.escape(title)}</b> <span style="opacity:0.85">{htmllib.escape(msg)}</span></div>
    </div>"""


def build_combat_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    dark_pal = [
        ("#14192d", "#3d1e2b"), ("#102320", "#1e1a2e"),
        ("#2a1618", "#161926"), ("#1c222e", "#2b2135"),
    ][variant]
    boss = GAME_BOSSES[s % len(GAME_BOSSES)]
    sk1, sk2 = GAME_SKILLS[s % len(GAME_SKILLS)], GAME_SKILLS[(s + 3) % len(GAME_SKILLS)]
    hp_pct = max(18, 92 - k * rng.randint(8, 16) - (s % 5) * 4)
    boss_pct = max(12, 86 - k * rng.randint(7, 15))
    dmg = 240 + (s * 37 + k * 145) % 980
    combo = 4 + (s + k * 3) % 18

    # Vary HUD layout position! (prevents cheating via constant bbox)
    layout_mode = (s // 4) % 3
    if layout_mode == 0:
        hud_style = "top:12px; left:14px; width:340px;"
        bbox = (14 / W, 12 / H, 354 / W, 94 / H)
    elif layout_mode == 1:
        hud_style = "top:12px; right:14px; width:340px;"
        bbox = (286 / W, 12 / H, 626 / W, 94 / H)
    else:
        hud_style = "top:14px; left:130px; width:380px;"
        bbox = (130 / W, 14 / H, 510 / W, 92 / H)

    # Moving enemy orbs & slash effects
    enemies = ""
    for j in range(4):
        ex = 80 + j * 130 + ((k * 36 + s * 19 + j * 23) % 70) - 35
        ey = 155 + int(28 * math.sin(j * 1.4 + k * 1.1 + s))
        ec = ["#e84b5f", "#f09c38", "#9c5df5", "#43c998"][(j + variant) % 4]
        enemies += f"""
        <div style="position:absolute; left:{ex}px; top:{ey}px; width:56px; height:56px; border-radius:50%;
          background:radial-gradient(circle at 35% 35%, #fff6d6, {ec} 55%, #2a1020);
          box-shadow:0 0 18px {ec}; border:2px solid rgba(255,245,200,0.75);">
          <div style="position:absolute; top:-10px; left:4px; width:48px; height:6px; background:#222; border-radius:3px;">
            <div style="width:{max(20, 88 - j*12 - k*14)}%; height:100%; background:#ff5247; border-radius:3px;"></div>
          </div>
        </div>"""

    px = 270 + int(48 * math.sin(k * 1.5 + s))
    slash_deg = -28 + k * 24
    toast = _toast_html(rng)
    ocr_text = f"HP {hp_pct}/100 ボス:{boss} コンボ {combo} {dmg} {sk1} {sk2}"
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:linear-gradient(180deg, {dark_pal[0]}, {dark_pal[1]}); color:#fff; position:relative; }}
    .ground {{ position:absolute; left:0; right:0; bottom:0; height:128px;
      background:repeating-linear-gradient(90deg, rgba(255,255,255,0.04) 0 40px, transparent 40px 80px),
                 linear-gradient(180deg, rgba(35,30,48,0.85), rgba(16,14,22,0.98)); }}
    .hud {{ position:absolute; {hud_style} background:rgba(12,16,28,0.82); border:1.5px solid #e6c675;
      border-radius:10px; padding:8px 12px; box-shadow:0 4px 16px rgba(0,0,0,0.45); }}
    .bar {{ height:10px; background:#2d3142; border-radius:5px; overflow:hidden; margin-top:3px; }}
    .skillbar {{ position:absolute; bottom:12px; right:16px; display:flex; gap:8px; }}
    .sk {{ background:rgba(18,22,38,0.88); border:1px solid #8ab4f8; border-radius:8px; padding:5px 10px; font-size:11px; }}
    </style></head><body>
      <div class="ground"></div>
      {enemies}
      <div style="position:absolute; left:{px}px; bottom:54px; width:44px; height:44px;
        background:#3db8ff; clip-path:polygon(50% 0%, 0% 100%, 100% 100%); filter:drop-shadow(0 0 12px #3db8ff);"></div>
      <div style="position:absolute; left:{px-22}px; top:142px; width:130px; height:12px; border-radius:50%;
        border-top:4px solid #ffe48a; transform:rotate({slash_deg}deg); opacity:0.9;"></div>
      <div style="position:absolute; left:{px+45}px; top:{128 - k*10}px; font-size:24px; font-weight:900;
        color:#ffea6b; text-shadow:0 2px 6px #c92020;">{dmg}!</div>
      <div class="hud">
        <div style="display:flex; justify-content:space-between; font-size:12px; font-weight:700;">
          <span style="color:#ffd86e;">{htmllib.escape(boss)}</span>
          <span style="color:#8cf0b2;">コンボ {combo}</span>
        </div>
        <div class="bar"><div style="width:{boss_pct}%; height:100%; background:linear-gradient(90deg,#f54747,#ff9f43);"></div></div>
        <div style="display:flex; justify-content:space-between; font-size:11px; margin-top:6px;">
          <span>HP {hp_pct}/100</span><span>MP {max(15, 78 - k*12)}/100</span>
        </div>
        <div class="bar" style="height:8px;"><div style="width:{hp_pct}%; height:100%; background:linear-gradient(90deg,#2ecc71,#6ef2a6);"></div></div>
      </div>
      <div class="skillbar">
        <div class="sk"><b>Q</b> {htmllib.escape(sk1)}</div>
        <div class="sk"><b>E</b> {htmllib.escape(sk2)}</div>
        <div class="sk" style="border-color:#ffd86e;"><b>R</b> 奥義</div>
      </div>
      {toast}
    </body></html>"""
    return html, bbox, ocr_text, 0.89


def build_menu_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    speaker, line = GAME_DIALOGUES[(s + k) % len(GAME_DIALOGUES)]
    bg = [("#1d2438", "#2d2536"), ("#202b24", "#1b202b"), ("#2d2320", "#1e202c"), ("#24283b", "#3a2d45")][variant]
    choices = ["はい、引き受けます", "もう少し詳しく聞く", "準備してから向かう"]
    sel = k % 3
    box_y = 212 if variant % 2 == 0 else 198
    bbox = (36 / W, box_y / H, 604 / W, 344 / H)
    toast = _toast_html(rng)
    ch_html = "".join(
        f'<div style="padding:3px 10px; font-size:11px; border-radius:4px; '
        f'background:{"#3e5c99" if i==sel else "rgba(255,255,255,0.06)"}; color:{"#fff" if i==sel else "#cbd5e1"};">'
        f'{"▶ " if i==sel else "　"}{htmllib.escape(c)}</div>'
        for i, c in enumerate(choices)
    )
    ocr_text = f"{speaker} {line} " + " ".join(choices)
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:linear-gradient(155deg,{bg[0]},{bg[1]}); color:#f1f5f9; position:relative; }}
    .title {{ position:absolute; top:20px; left:240px; font-size:20px; font-weight:800; color:#f7d77d; letter-spacing:2px; }}
    .sub {{ position:absolute; top:50px; left:240px; font-size:12px; color:#b8c3d9; }}
    .port {{ position:absolute; left:48px; top:38px; width:142px; height:158px; border-radius:14px;
      background:linear-gradient(180deg,#47557a,#2a3148); border:2px solid #cbd5e1;
      display:flex; flex-direction:column; align-items:center; justify-content:center; }}
    .dlg {{ position:absolute; left:36px; top:{box_y}px; width:568px; height:{344 - box_y}px;
      background:rgba(15,20,34,0.92); border:2px solid #e2c275; border-radius:12px; padding:12px 16px;
      display:flex; gap:14px; box-shadow:0 8px 24px rgba(0,0,0,0.45); }}
    </style></head><body>
      <div class="port">
        <div style="width:54px;height:54px;border-radius:50%;background:#f2cfa8;margin-bottom:8px;"></div>
        <div style="width:88px;height:54px;border-radius:42px 42px 8px 8px;background:#5971a8;"></div>
      </div>
      <div class="title">クエスト進行：第{(s%6)+1}章</div>
      <div class="sub">所持金 {1250 + s*180}G　／　回復薬 ×{3 + (s%4)}　／　Lv.{18 + s}</div>
      <div class="dlg">
        <div style="flex:1;">
          <div style="display:inline-block; background:#d6a947; color:#111; font-weight:800; font-size:11px;
            padding:2px 8px; border-radius:4px; margin-bottom:6px;">{htmllib.escape(speaker)}</div>
          <div style="font-size:14px; line-height:1.55; color:#fff;">{htmllib.escape(line)}</div>
        </div>
        <div style="width:168px; display:flex; flex-direction:column; justify-content:center; gap:4px; border-left:1px solid rgba(255,255,255,0.16); padding-left:10px;">
          {ch_html}
        </div>
      </div>
      {toast}
    </body></html>"""
    return html, bbox, ocr_text, 0.94


def build_video_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    dark = (variant % 2 == 0)
    bg = "#0f0f0f" if dark else "#f9f9f9"
    fg = "#f1f1f1" if dark else "#0f0f0f"
    sub_fg = "#aaaaaa" if dark else "#606060"
    card_bg = "#202020" if dark else "#eaeaea"
    title = VIDEO_TITLES[s % len(VIDEO_TITLES)]
    ch = VIDEO_CHANNELS[s % len(VIDEO_CHANNELS)]
    subtitle = VIDEO_SUBS[(s + k) % len(VIDEO_SUBS)]

    # Standard watch page (with right sidebar) vs cinema/fullscreen-like player
    cinema = (variant >= 2)
    pw = 640 if cinema else 442
    ph = 290 if cinema else 248
    sub_top = ph - 52
    bbox = (24 / W, (sub_top - 4) / H, (pw - 24) / W, (ph - 12) / H)

    scene_grad = [
        ("#1a2b4c", "#d97b59"), ("#1d3b32", "#7ab08b"),
        ("#2e1f47", "#9a5c7e"), ("#202a38", "#5e83a6"),
    ][(s + k) % 4]
    moon_x = 120 + (k * 65 + s * 23) % 240
    pct = 18 + (s * 9 + k * 21) % 72

    sidebar = ""
    if not cinema:
        items = ""
        for i in range(4):
            rt = VIDEO_TITLES[(s + i + 1) % len(VIDEO_TITLES)]
            items += f"""<div style="display:flex; gap:6px; margin-bottom:8px;">
              <div style="width:74px; height:42px; border-radius:5px; background:linear-gradient(135deg,#3b4f6e,#8b5b7a); flex-shrink:0;"></div>
              <div style="font-size:9px; line-height:1.3; color:{fg}; overflow:hidden;">{htmllib.escape(rt[:20])}…</div>
            </div>"""
        sidebar = f"""<div style="width:186px; padding:8px; border-left:1px solid rgba(128,128,128,0.2);">{items}</div>"""

    toast = _toast_html(rng)
    ocr_text = f"{title} {ch} {subtitle}"
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:{bg}; color:{fg}; display:flex; flex-direction:column; }}
    .nav {{ height:30px; padding:0 12px; display:flex; align-items:center; justify-content:space-between;
      border-bottom:1px solid rgba(128,128,128,0.2); font-size:11px; flex-shrink:0; }}
    .main {{ display:flex; flex:1; overflow:hidden; }}
    .player {{ position:relative; width:{pw}px; height:{ph}px;
      background:linear-gradient(180deg,{scene_grad[0]},{scene_grad[1]}); overflow:hidden; flex-shrink:0; }}
    .subbox {{ position:absolute; left:24px; right:24px; top:{sub_top}px;
      background:rgba(0,0,0,0.78); color:#fff; border-radius:6px; padding:5px 12px;
      font-size:14px; font-weight:700; text-align:center; line-height:1.3; }}
    </style></head><body>
      <div class="nav">
        <div><span style="color:#ff3b30; font-weight:900;">▶</span> <b>StreamView</b></div>
        <div style="background:{card_bg}; border-radius:12px; padding:2px 16px; color:{sub_fg}; font-size:10px;">検索...</div>
        <div style="font-size:10px; color:{sub_fg};">登録チャンネル</div>
      </div>
      <div class="main">
        <div style="width:{pw}px; flex-shrink:0;">
          <div class="player">
            <div style="position:absolute; left:{moon_x}px; top:38px; width:46px; height:46px; border-radius:50%; background:#fff2bd; box-shadow:0 0 28px #ffe48f;"></div>
            <div style="position:absolute; left:-20px; bottom:30px; width:260px; height:110px; background:#1b2230; clip-path:polygon(0% 100%, 48% 12%, 100% 100%); opacity:0.85;"></div>
            <div style="position:absolute; right:-10px; bottom:30px; width:300px; height:130px; background:#131824; clip-path:polygon(0% 100%, 52% 0%, 100% 100%); opacity:0.9;"></div>
            <div style="position:absolute; left:{180 + k*22}px; bottom:56px; width:28px; height:64px; background:#0d1018; border-radius:14px 14px 0 0;"></div>
            <div class="subbox">{htmllib.escape(subtitle)}</div>
            <div style="position:absolute; left:0; right:0; bottom:0; height:4px; background:rgba(255,255,255,0.28);">
              <div style="width:{pct}%; height:100%; background:#ff0033;"></div>
            </div>
          </div>
          <div style="padding:8px 12px;">
            <div style="font-size:12px; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{htmllib.escape(title)}</div>
            <div style="font-size:10px; color:{sub_fg}; margin-top:2px;">{htmllib.escape(ch)}　・　{(s+2)*4.2:.1f}万回視聴　・　2時間前</div>
          </div>
        </div>
        {sidebar}
      </div>
      {toast}
    </body></html>"""
    return html, bbox, ocr_text, 0.93


def build_sns_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    dark = (variant % 2 == 1)
    bg = "#0d1117" if dark else "#ffffff"
    fg = "#e6edf3" if dark else "#0f1419"
    sub = "#8b949e" if dark else "#536471"
    bd = "#30363d" if dark else "#eff3f4"
    accent = "#1d9bf0"
    p1 = SNS_POSTS[(s + k) % len(SNS_POSTS)]
    p2 = SNS_POSTS[(s + k + 2) % len(SNS_POSTS)]
    bbox = (96 / W, 38 / H, 476 / W, 244 / H)
    has_img = ((s + variant) % 2 == 0)
    attach = ""
    if has_img:
        attach = f"""<div style="margin-top:6px; height:84px; border-radius:10px;
          background:linear-gradient(125deg,#355c7d,#6c5b7b,#c06c84); display:flex; align-items:center;
          justify-content:center; color:#fff; font-weight:700; font-size:12px;">📎 添付画像・スクリーンショット</div>"""
    toast = _toast_html(rng)
    ocr_text = f"{p1[0]} {p1[1]} {p1[3]} {p1[7]} {p2[0]} {p2[3]}"
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:{bg}; color:{fg}; display:flex; }}
    .left {{ width:96px; border-right:1px solid {bd}; padding:10px; font-size:11px; flex-shrink:0; }}
    .mid {{ width:380px; border-right:1px solid {bd}; flex-shrink:0; }}
    .right {{ flex:1; padding:10px; font-size:10px; color:{sub}; }}
    .tabs {{ display:flex; border-bottom:1px solid {bd}; height:32px; font-size:11px; font-weight:700; }}
    .tab {{ flex:1; display:flex; align-items:center; justify-content:center; }}
    .post {{ padding:10px 12px; border-bottom:1px solid {bd}; display:flex; gap:8px; }}
    .av {{ width:32px; height:32px; border-radius:50%; background:{accent}; flex-shrink:0;
      display:flex; align-items:center; justify-content:center; color:#fff; font-weight:800; font-size:12px; }}
    </style></head><body>
      <div class="left">
        <div style="font-size:18px; font-weight:900; margin-bottom:14px;">𝕏</div>
        <div style="margin-bottom:10px; font-weight:700;">ホーム</div>
        <div style="margin-bottom:10px; color:{sub};">話題</div>
        <div style="margin-bottom:10px; color:{sub};">通知</div>
        <div style="margin-bottom:10px; color:{sub};">ブックマーク</div>
      </div>
      <div class="mid">
        <div class="tabs">
          <div class="tab" style="border-bottom:3px solid {accent};">おすすめ</div>
          <div class="tab" style="color:{sub};">フォロー中</div>
        </div>
        <div class="post">
          <div class="av">{htmllib.escape(p1[0][0])}</div>
          <div style="flex:1;">
            <div style="font-size:11px;"><b>{htmllib.escape(p1[0])}</b> <span style="color:{sub};">{htmllib.escape(p1[1])} · {htmllib.escape(p1[2])}</span></div>
            <div style="font-size:12px; line-height:1.45; margin-top:3px;">{htmllib.escape(p1[3])} <span style="color:{accent};">{htmllib.escape(p1[7])}</span></div>
            {attach}
            <div style="display:flex; justify-content:space-between; color:{sub}; font-size:10px; margin-top:6px; padding-right:28px;">
              <span>💬 {p1[6]}</span><span>🔁 {p1[4]}</span><span>♥ {p1[5]}</span><span>📊</span>
            </div>
          </div>
        </div>
        <div class="post">
          <div class="av" style="background:#8b5cf6;">{htmllib.escape(p2[0][0])}</div>
          <div style="flex:1;">
            <div style="font-size:11px;"><b>{htmllib.escape(p2[0])}</b> <span style="color:{sub};">{htmllib.escape(p2[1])} · {htmllib.escape(p2[2])}</span></div>
            <div style="font-size:11px; line-height:1.45; margin-top:2px;">{htmllib.escape(p2[3])}</div>
          </div>
        </div>
      </div>
      <div class="right">
        <div style="font-weight:700; color:{fg}; margin-bottom:8px;">トレンド</div>
        <div style="margin-bottom:8px;">#モバイルAI<br><span style="font-size:9px;">1.2万件のポスト</span></div>
        <div style="margin-bottom:8px;">#同時視聴<br><span style="font-size:9px;">8,430件</span></div>
        <div>#個人開発<br><span style="font-size:9px;">5,210件</span></div>
      </div>
      {toast}
    </body></html>"""
    return html, bbox, ocr_text, 0.95


def build_article_html(rng, s, variant, k, scrollable: bool = False):
    font = JP_FONTS[s % len(JP_FONTS)]
    dark = (variant == 3 and not scrollable)
    bg = "#181a1f" if dark else "#f8f9fa"
    card = "#22252c" if dark else "#ffffff"
    fg = "#e5e7eb" if dark else "#1f2937"
    sub = "#9ca3af" if dark else "#6b7280"
    bd = "#374151" if dark else "#e5e7eb"
    head = ARTICLE_HEADS[s % len(ARTICLE_HEADS)]
    p1 = ARTICLE_PARAS[(s + k) % len(ARTICLE_PARAS)]
    p2 = ARTICLE_PARAS[(s + k + 1) % len(ARTICLE_PARAS)]
    p3 = ARTICLE_PARAS[(s + k + 2) % len(ARTICLE_PARAS)]
    wiki_style = (variant % 2 == 0)
    if wiki_style:
        bbox = (28 / W, 42 / H, 456 / W, 318 / H)
        aside = f"""<div style="width:146px; border:1px solid {bd}; background:{bg}; padding:8px; font-size:9px; flex-shrink:0; height:fit-content;">
          <div style="font-weight:700; text-align:center; background:#cbd5e1; color:#111; padding:3px; margin-bottom:6px;">概要データ</div>
          <div style="height:68px; background:linear-gradient(135deg,#607d8b,#90a4ae); margin-bottom:6px;"></div>
          <div>分野: 情報工学</div><div>更新: 2026年12月</div><div>検証: CPU実測</div>
        </div>"""
    else:
        bbox = (68 / W, 44 / H, 572 / W, 316 / H)
        aside = ""
    pad_x = "28px" if wiki_style else "68px"
    extra_scroll = ""
    if scrollable:
        extra_scroll = "".join(
            f'<p style="font-size:11px; line-height:1.75; margin-top:10px;">{htmllib.escape(ARTICLE_PARAS[(s + i) % len(ARTICLE_PARAS)])}</p>'
            for i in range(6)
        )
    toast = "" if scrollable else _toast_html(rng)
    ocr_text = f"{head} {p1} {p2}"
    body_h = "auto" if scrollable else "360px"
    ov = "visible" if scrollable else "hidden"
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>
    * {{ box-sizing:border-box; margin:0; padding:0; }}
    html, body {{ width:640px; height:{body_h}; overflow:{ov}; font-family:{font}; background:{bg}; color:{fg}; }}
    .hdr {{ height:32px; background:{card}; border-bottom:1px solid {bd}; padding:0 18px;
      display:flex; align-items:center; justify-content:space-between; font-size:11px; }}
    .wrap {{ padding:12px {pad_x}; display:flex; gap:16px; }}
    .art {{ flex:1; background:{card}; border:1px solid {bd}; border-radius:6px; padding:12px 16px; }}
    </style></head><body>
      <div class="hdr">
        <b>{ "百科事典・技術解説" if wiki_style else "テック記事ログ" }</b>
        <span style="color:{sub}; font-size:10px;">ホーム ／ 技術 ／ 解説記事 ／ 検索</span>
      </div>
      <div class="wrap">
        <div class="art">
          <h1 style="font-size:16px; line-height:1.35; border-bottom:2px solid #3b82f6; padding-bottom:5px;">{htmllib.escape(head)}</h1>
          <div style="font-size:9px; color:{sub}; margin:5px 0 8px;">公開 2026-12-20 ・ 読了目安 4分 ・ 日本語技術記事</div>
          <p style="font-size:11px; line-height:1.7;">{htmllib.escape(p1)}</p>
          <p style="font-size:11px; line-height:1.7; margin-top:8px;">{htmllib.escape(p2)}</p>
          <p style="font-size:11px; line-height:1.7; margin-top:8px;">{htmllib.escape(p3)}</p>
          {extra_scroll}
        </div>
        {aside}
      </div>
      {toast}
    </body></html>"""
    return html, bbox, ocr_text, 0.96


def build_static_idle_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    dark = (variant % 2 == 0)
    bg = "#141820" if dark else "#edf1f5"
    fg = "#dbe4ee" if dark else "#334155"
    sub = "#6b7280"
    hh = 10 + (s % 12)
    mm = 20 + (s * 3) % 35
    colon = ":" if k % 2 == 0 else " "
    icons = "".join(
        f'<div style="width:46px; height:46px; border-radius:12px; background:{"#222938" if dark else "#dbe2ea"};"></div>'
        for _ in range(6)
    )
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:{bg}; color:{fg}; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:18px; }}
    </style></head><body>
      <div style="font-size:48px; font-weight:300; letter-spacing:2px;">{hh:02d}{colon}{mm:02d}</div>
      <div style="display:flex; gap:14px;">{icons}</div>
      <div style="font-size:11px; color:{sub};">待機中 — 新しい変化はありません</div>
    </body></html>"""
    return html, (0.0, 0.0, 1.0, 1.0), f"{hh:02d}:{mm:02d} 待機中", 0.95


def build_flashing_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    bg = "#12151c" if variant % 2 == 0 else "#f3f4f6"
    fg = "#94a3b8" if variant % 2 == 0 else "#475569"
    # Frame 0 and 2 echo the same loading state; frame 1 flips indicator phase
    active = (k % 2 == 1)
    bar_w = 240 if active else 90
    rot = 180 if active else 0
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:{bg}; color:{fg}; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; }}
    </style></head><body>
      <div style="width:44px; height:44px; border-radius:50%; border:5px solid rgba(148,163,184,0.25);
        border-top-color:#38bdf8; transform:rotate({rot}deg);"></div>
      <div style="width:300px; height:10px; border-radius:5px; background:rgba(148,163,184,0.2); overflow:hidden;">
        <div style="width:{bar_w}px; height:100%; background:#38bdf8;"></div>
      </div>
      <div style="font-size:12px;">読み込み中… しばらくお待ちください</div>
    </body></html>"""
    return html, (0.0, 0.0, 1.0, 1.0), "読み込み中", 0.90


def build_blackout_html(rng, s, variant, k):
    font = JP_FONTS[s % len(JP_FONTS)]
    # Realistic DRM blackout: mostly pure black, some with ultra-dim gray watermark (still near-black)
    msg_col = "#040404" if variant % 2 == 0 else "#060606"
    html = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>{_base_style(font)}
    body {{ background:#000; color:{msg_col}; display:flex; align-items:center; justify-content:center; font-size:12px; }}
    </style></head><body>DRM保護されたコンテンツのため表示できません</body></html>"""
    return html, (0.0, 0.0, 1.0, 1.0), "", 0.0


def apply_blur_and_glare(im: Image.Image, rng: random.Random, s: int, k: int) -> Image.Image:
    """Realistic unreadable frame: strong Gaussian blur + optional low-light dimming or screen glare."""
    arr = np.asarray(im, dtype=np.float32)
    radius = rng.uniform(7.5, 13.5)
    im_b = im.filter(ImageFilter.GaussianBlur(radius=radius))
    arr = np.asarray(im_b, dtype=np.float32)
    mode = (s + k) % 3
    if mode == 0:
        # low-light dark crush
        arr = arr * rng.uniform(0.28, 0.45) + rng.uniform(4, 14)
    elif mode == 1:
        # overexposed glare spot
        yy, xx = np.mgrid[0:H, 0:W]
        cx, cy = rng.uniform(0.25, 0.75) * W, rng.uniform(0.25, 0.75) * H
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (180.0 ** 2)
        glare = np.exp(-d2)[:, :, None] * rng.uniform(110, 175)
        arr = arr * 0.65 + glare
    else:
        # heavy motion blur kernel
        ksize = rng.choice([15, 21, 25])
        kern = np.zeros((ksize, ksize), dtype=np.float32)
        kern[ksize // 2, :] = 1.0 / ksize
        arr = cv2.filter2D(arr, -1, kern)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def generate_jp_virtual(out_dir: Path, manifest_path: Path, contact_sheet_path: Path):
    jobs_path = out_dir / "edge_jobs.jsonl"
    raw_dir = out_dir / "raw_png"
    img_dir = out_dir / "images"
    raw_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    jobs = []
    meta = []
    for cat in sd.CATS:
        for s in range(N_SOURCES):
            split = sd.split_for_source(s)
            variant = s % 4
            source_id = f"{cat.name}_s{s:02d}"
            rng = random.Random(SEED_BASE + hash(source_id) % 1_000_000)
            scroll_html_key = f"scroll_{source_id}"
            scroll_html = None
            scroll_bbox = None
            scroll_ocr = None
            scroll_conf = 0.96
            for k in range(FRAMES_PER_SOURCE):
                rid = f"{cat.name}_s{s:02d}_f{k}"
                out_png = raw_dir / f"{rid}.png"
                html_key = None
                scroll_y = None
                blur_post = False
                if cat.name == "gameplay_combat":
                    html, bbox, ocr_t, ocr_c = build_combat_html(rng, s, variant, k)
                elif cat.name == "gameplay_menu":
                    html, bbox, ocr_t, ocr_c = build_menu_html(rng, s, variant, k)
                elif cat.name == "video_dialogue":
                    html, bbox, ocr_t, ocr_c = build_video_html(rng, s, variant, k)
                elif cat.name == "sns_feed":
                    html, bbox, ocr_t, ocr_c = build_sns_html(rng, s, variant, k)
                elif cat.name == "web_article":
                    html, bbox, ocr_t, ocr_c = build_article_html(rng, s, variant, k, scrollable=False)
                elif cat.name == "static_idle":
                    html, bbox, ocr_t, ocr_c = build_static_idle_html(rng, s, variant, k)
                elif cat.name == "pan_scroll":
                    if scroll_html is None:
                        scroll_html, scroll_bbox, scroll_ocr, scroll_conf = build_article_html(rng, s, variant, 0, scrollable=True)
                    html, bbox, ocr_t, ocr_c = scroll_html, scroll_bbox, scroll_ocr, scroll_conf
                    html_key = scroll_html_key
                    scroll_y = k * (24 + (s % 4) * 10)  # smooth vertical scroll (24-54 px/frame)
                elif cat.name == "flashing_ui_loop":
                    html, bbox, ocr_t, ocr_c = build_flashing_html(rng, s, variant, k)
                elif cat.name == "blackout_drm":
                    html, bbox, ocr_t, ocr_c = build_blackout_html(rng, s, variant, k)
                elif cat.name == "blurry_unreadable":
                    base_kind = (s + k) % 3
                    if base_kind == 0:
                        html, _, _, _ = build_video_html(rng, s, variant, k)
                    elif base_kind == 1:
                        html, _, _, _ = build_article_html(rng, s, variant, k, scrollable=False)
                    else:
                        html, _, _, _ = build_combat_html(rng, s, variant, k)
                    bbox, ocr_t, ocr_c = (0.0, 0.0, 1.0, 1.0), "判読不能", 0.22
                    blur_post = True
                else:
                    raise ValueError(cat.name)

                jobs.append({
                    "id": rid,
                    "html": html,
                    "html_key": html_key,
                    "scroll_y": scroll_y,
                    "out_png": str(out_png),
                })
                meta.append({
                    "id": rid, "source_id": source_id, "session_id": source_id,
                    "frame_idx": k, "split": split, "category": cat.name,
                    "is_positive": int(cat.positive), "speak_gt": int(cat.positive),
                    "scene_gt": cat.scene, "bbox_gt": [round(float(x), 4) for x in bbox],
                    "bbox_priority": cat.priority, "bbox_valid": bool(cat.positive),
                    "width": W, "height": H, "template_variant": variant,
                    "ocr_text": ocr_t, "ocr_conf": ocr_c, "blur_post": blur_post,
                    "raw_png": str(out_png),
                    "image_rel": f"images/{split}/{rid}.jpg",
                })

    with jobs_path.open("w", encoding="utf-8") as f:
        for j in jobs:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")

    node_script = Path(__file__).resolve().parent / "render_jp_edge.mjs"
    print(f"Launching Headless Edge CDP for {len(jobs)} Japanese HTML/CSS frames...")
    subprocess.run(["node", str(node_script), str(jobs_path)], check=True)

    # Post-process PNG -> JPEG, apply blur/glare perturbations, compute exact 13 features + JavaFilterPort
    records = []
    # Group by source_id in exact frame order
    by_src = {}
    for m in meta:
        by_src.setdefault(m["source_id"], []).append(m)

    for src_id in sorted(by_src.keys()):
        items = sorted(by_src[src_id], key=lambda x: x["frame_idx"])
        prev_im = None
        prev_l = None
        filt = sd.JavaFilterPort()
        for m in items:
            im = Image.open(m["raw_png"]).convert("RGB")
            if im.size != (W, H):
                im = im.resize((W, H), Image.Resampling.BILINEAR)
            if m["blur_post"]:
                im = apply_blur_and_glare(im, random.Random(SEED_BASE + hash(m["id"]) % 99999), 0, m["frame_idx"])
            out_jpg = out_dir / m["image_rel"]
            out_jpg.parent.mkdir(parents=True, exist_ok=True)
            im.save(out_jpg, "JPEG", quality=86, subsampling=1)

            ocr_list = [{"text": m["ocr_text"], "conf": m["ocr_conf"], "bbox": [10, 10, 300, 40]}] if m["ocr_text"] else []
            feats = sd.compute_frame_features(im, prev_im, prev_l, ocr_list)
            fp = sd.baseline_features(im)
            now_ms = m["frame_idx"] * 12_000
            dec = filt.evaluate(fp, now_ms)
            filter_allowed = dec["action"] == "ALLOW_VISION"
            if filter_allowed:
                filt.note_sent(fp["dhash"], now_ms)
            tf_skip, tf_reason = sd.text_first_skip(m["category"], ocr_list)
            allowed = bool(filter_allowed or tf_skip)
            roi, roi_label = sd.baseline_roi_box(prev_im, im, ocr_list, m["frame_idx"])

            rec = {
                "id": m["id"], "source_id": m["source_id"], "session_id": m["session_id"],
                "frame_idx": m["frame_idx"], "split": m["split"], "category": m["category"],
                "is_positive": m["is_positive"], "speak_gt": m["speak_gt"],
                "scene_gt": m["scene_gt"], "bbox_gt": m["bbox_gt"],
                "bbox_priority": m["bbox_priority"], "bbox_valid": m["bbox_valid"],
                "width": W, "height": H, "template_variant": m["template_variant"],
                "ocr_chars": len(m["ocr_text"]), "ocr_conf": m["ocr_conf"],
                "features": {kk: round(float(vv), 6) for kk, vv in feats.items()},
                "image_rel": m["image_rel"],
                "baseline": {
                    "action": dec["action"], "filter_allowed": bool(filter_allowed),
                    "text_first_skip": bool(tf_skip), "text_first_reason": tf_reason,
                    "allowed": bool(allowed), "reason": dec["reason"],
                    "hsv": round(float(dec["hsv"]), 6), "mc": round(float(dec["mc"]), 6),
                    "dx": int(dec["dx"]), "dy": int(dec["dy"]),
                    "roi": [round(float(x), 4) for x in roi], "roi_label": roi_label,
                },
            }
            records.append(rec)
            prev_im, prev_l = im, sd._luma(im)

    records.sort(key=lambda r: ({"train": 0, "val": 1, "test": 2}[r["split"]], r["category"], r["source_id"], r["frame_idx"]))
    chk = sd.leakage_check(records)
    if chk["leaks"]:
        raise SystemExit(f"Leakage detected: {chk['leaks']}")

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Japanese contact sheet (1 representative test frame per category)
    tw, th, pad, lh = 256, 144, 8, 22
    cols, rows = 5, 2
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lh + pad) + pad), (24, 26, 30))
    d = ImageDraw.Draw(sheet)
    jp_f = _jp_pil_font(12, bold=True)
    for i, cat in enumerate(sd.CATS):
        r = next(r for r in records if r["category"] == cat.name and r["split"] == "test" and r["frame_idx"] == 1)
        im = Image.open(out_dir / r["image_rel"]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        cx = pad + (i % cols) * (tw + pad)
        cy = pad + (i // cols) * (th + lh + pad)
        sheet.paste(im, (cx, cy + lh))
        tag = f"{cat.name} ({'POS' if r['is_positive'] else 'NEG'})"
        d.text((cx + 2, cy + 3), tag, font=jp_f, fill=(240, 240, 240))
    contact_sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(contact_sheet_path, "JPEG", quality=88)
    print(f"JP virtual dataset complete: {len(records)} frames, leaks={len(chk['leaks'])}, contact_sheet={contact_sheet_path}")
    return chk


def build_real_wiki_ood(wiki_dir: Path, out_dir: Path, manifest_path: Path):
    """Build real Japanese Wikipedia CC BY-SA 4.0 OOD evaluation sequences:
    For each real screenshot (15 pages), create:
      - normal (web_article, POS, frame 0=fresh / frame 1=slight scroll or read)
      - static_idle (same exact frame twice -> NEG on frame 1)
      - pan_scroll (vertical shifted crop of same real screenshot -> NEG on frame 1)
    Total: 15 pages * 3 sequences * 2 frames = 90 OOD frames (using real captured pixels!).
    """
    jpgs = sorted(wiki_dir.glob("s*_web_ja.jpg"))
    if not jpgs:
        raise SystemExit(f"No real wiki ja jpgs found in {wiki_dir}")
    img_out = out_dir / "images"
    img_out.mkdir(parents=True, exist_ok=True)
    records = []
    for idx, p in enumerate(jpgs):
        src_full = Image.open(p).convert("RGB")
        sw, sh = src_full.size
        # Crop realistic 16:9 viewport windows from the real mobile/desktop screenshot
        crop_w = sw
        crop_h = min(sh, int(sw * H / W))

        seqs = [
            ("real_web_ja_pos", True, "web_article", [0, 0]),          # fresh page view (frame 0 only scored as fresh POS, frame 1 static)
            ("real_web_ja_static", False, "unknown", [0, 0]),          # duplicate static frame (frame 1 NEG)
            ("real_web_ja_scroll", False, "web_article", [0, max(18, min(64, (sh - crop_h) // 3))]),  # real pixel vertical scroll (frame 1 NEG)
        ]
        for seq_kind, first_pos, scene_gt, offsets in seqs:
            prev_im = None
            prev_l = None
            filt = sd.JavaFilterPort()
            for k, oy in enumerate(offsets):
                # Evaluate frame 0 of pos sequence as POS; frame 1 of static/scroll as NEG
                if seq_kind == "real_web_ja_pos" and k == 1:
                    continue
                y0 = min(max(0, oy), max(0, sh - crop_h))
                crop = src_full.crop((0, y0, crop_w, y0 + crop_h)).resize((W, H), Image.Resampling.BILINEAR)
                if seq_kind == "real_web_ja_scroll" and k == 1 and sh <= crop_h + 10:
                    # Fallback real scroll shift if screenshot was exact 16:9
                    arr = np.asarray(crop, dtype=np.uint8)
                    arr = np.roll(arr, -36, axis=0)
                    crop = Image.fromarray(arr, "RGB")
                rid = f"{p.stem}_{seq_kind}_f{k}"
                rel = f"images/{rid}.jpg"
                crop.save(out_dir / rel, "JPEG", quality=88, subsampling=1)
                ocr_list = [{"text": "ウィキペディア 日本語記事 本文 解説 概要 出典 関連項目 外部リンク", "conf": 0.90, "bbox": [16, 40, 600, 320]}]
                feats = sd.compute_frame_features(crop, prev_im, prev_l, ocr_list)
                fp = sd.baseline_features(crop)
                dec = filt.evaluate(fp, k * 12_000)
                if dec["action"] == "ALLOW_VISION":
                    filt.note_sent(fp["dhash"], k * 12_000)
                tf_skip, _ = sd.text_first_skip("web_article", ocr_list)

                # Score label: frame 0 of pos is POS; frame 1 of static/scroll is NEG; frame 0 of static/scroll is context-only
                eval_role = "pos_fresh" if seq_kind == "real_web_ja_pos" else (
                    "neg_static" if (seq_kind == "real_web_ja_static" and k == 1) else (
                        "neg_scroll" if (seq_kind == "real_web_ja_scroll" and k == 1) else "context_only"
                    )
                )
                rec = {
                    "id": rid, "source_id": p.stem, "frame_idx": k,
                    "seq_kind": seq_kind, "eval_role": eval_role,
                    "speak_gt": 1 if eval_role == "pos_fresh" else (0 if eval_role.startswith("neg_") else 1),
                    "scene_gt": scene_gt if eval_role != "neg_static" else "unknown",
                    "bbox_gt": [0.05, 0.12, 0.95, 0.90], "bbox_valid": False,
                    "features": {kk: round(float(vv), 6) for kk, vv in feats.items()},
                    "image_rel": rel,
                    "baseline": {
                        "action": dec["action"], "filter_allowed": dec["action"] == "ALLOW_VISION",
                        "text_first_skip": bool(tf_skip),
                        "allowed": bool(dec["action"] == "ALLOW_VISION" or tf_skip),
                    },
                }
                records.append(rec)
                prev_im, prev_l = crop, sd._luma(crop)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Real Wiki JA OOD complete: {len(jpgs)} real pages -> {len(records)} frames")
    return {"pages": len(jpgs), "frames": len(records)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out-data", required=True)
    args = ap.parse_args()
    scratch = Path(args.scratch)
    out_data = Path(args.out_data)

    # 1. Generate realistic Japanese virtual dataset via Headless Edge CDP
    jp_chk = generate_jp_virtual(
        scratch / "jp_virtual",
        out_data / "jp_virtual_manifest.jsonl",
        out_data / "jp_virtual_contact_sheet.jpg",
    )
    # 2. Generate original English PIL baseline dataset in scratch for cross-domain OOD check
    en_out = scratch / "en_synth"
    en_recs = sd.generate_dataset(en_out, save_images=True)
    with (en_out / "en_manifest.jsonl").open("w", encoding="utf-8") as f:
        for r in en_recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"EN baseline dataset complete: {len(en_recs)} frames")

    # 3. Build real Japanese Wikipedia CC BY-SA 4.0 OOD set
    wiki_chk = build_real_wiki_ood(
        scratch / "real_wiki_ja",
        scratch / "real_wiki_ja_eval",
        out_data / "real_wiki_ja_ood_manifest.jsonl",
    )
    (out_data / "dataset_summary.json").write_text(
        json.dumps({
            "schema": "engawa-sensenova-jp-virtual-eval-v1",
            "seed": SEED_BASE,
            "jp_virtual": jp_chk,
            "en_synth_n": len(en_recs),
            "real_wiki_ja_ood": wiki_chk,
            "notes": "Synthetic Japanese HTML/CSS rendered via local Headless Microsoft Edge CDP + real CC BY-SA 4.0 Japanese Wikipedia captures (kept outside Git).",
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
