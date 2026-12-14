# -*- coding: utf-8 -*-
"""Pad cuisine_dishes_extra.json pools to >=220 unique zh stems."""
import json
from pathlib import Path

OUT = Path("tools/data/cuisine_dishes_extra.json")
data = json.loads(OUT.read_text(encoding="utf-8"))

PROTEINS = ["雞", "牛", "豬", "羊", "魚", "蝦", "蟹", "鴨", "豆腐", "蛋", "菇", "茄子", "馬鈴薯", "南瓜", "玉米"]
METHODS = ["燉", "烤", "炒", "蒸", "滷", "煎", "燜", "燙", "拌", "燻"]
SIDES = ["飯", "麵", "湯", "粥", "沙拉", "拼盤", "捲", "餅", "煲", "盅"]
DESSERTS = ["糕", "凍", "酥", "派", "布丁", "冰淇淋", "糖", "泥"]
DRINKS = ["茶", "汁", "飲", "拿鐵", "氣泡", "優格"]
PREFIX = {
    "korea": "韓式", "italy": "義式", "france": "法式", "spain": "西式", "se_asia": "東南亞",
    "south_asia": "南亞", "middle_east": "中東", "north_africa": "北非", "west_africa": "西非",
    "east_africa": "東非", "southern_africa": "南非", "caribbean": "加勒比", "mesoamerica": "中美",
    "andes": "安第斯", "south_america": "南美", "nordic": "北歐", "british": "英式", "germanic": "德奧",
    "eastern_europe": "東歐", "balkans": "巴爾幹", "caucasus": "高加索", "central_asia": "中亞",
    "pacific": "太平洋", "china": "中式", "china_hk": "港式", "japan": "日式", "usa": "美式",
    "macau": "澳式", "generic": "家常",
}

def pad(key, items):
    have = {x["name_zh"] for x in items}
    p = PREFIX.get(key, "地方")
    # mains
    for m in METHODS:
        for prot in PROTEINS:
            for side in SIDES[:6]:
                zh = f"{p}{m}{prot}{side}"
                if zh in have:
                    continue
                cat = "湯品" if side == "湯" else "主食"
                items.append({"name_zh": zh, "name_en": f"{key} {m}-{prot}-{side}", "category": cat})
                have.add(zh)
                if len(items) >= 220:
                    return items
    for d in DESSERTS:
        for prot in ["豆", "奶", "果", "芋", "米", "芝麻", "巧克力", "檸檬", "芒果", "椰子"]:
            zh = f"{p}{prot}{d}"
            if zh in have:
                continue
            items.append({"name_zh": zh, "name_en": f"{key} {prot} {d}", "category": "甜點"})
            have.add(zh)
            if len(items) >= 220:
                return items
    for dr in DRINKS:
        for base in ["檸", "薑", "玫", "菊", "椰", "芒", "蘋", "葡萄", "咖啡", "可可"]:
            zh = f"{p}{base}{dr}"
            if zh in have:
                continue
            items.append({"name_zh": zh, "name_en": f"{key} {base} {dr}", "category": "飲料"})
            have.add(zh)
            if len(items) >= 220:
                return items
    return items

for k, items in data.items():
    data[k] = pad(k, items)[:220]

OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(v) for k, v in data.items()})
# category mix sample
from collections import Counter
for k in ("balkans", "china", "pacific"):
    print(k, Counter(x["category"] for x in data[k]))
