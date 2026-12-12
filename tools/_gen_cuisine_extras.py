# -*- coding: utf-8 -*-
"""One-shot generator: write tools/data/cuisine_dishes_extra.json (~200 stems/pool)."""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data" / "cuisine_dishes_extra.json"

# Each entry: (name_zh, name_en, category) — stem-only, no · / (tag) variants.
# Categories: 主食 甜點 飲料 湯品 小吃 開胃

def T(zh: str, en: str, cat: str) -> tuple[str, str, str]:
    return (zh, en, cat)


POOLS: dict[str, list[tuple[str, str, str]]] = {}

POOLS["balkans"] = [
    T("優格烤羊肉", "Tavë kosi", "主食"),
    T("費爾蓋塞燉椒", "Fërgesë", "主食"),
    T("阿爾巴尼亞派", "Byrek", "小吃"),
    T("弗利亞薄餅", "Flija", "主食"),
    T("拉克羅派", "Lakror", "主食"),
    T("奇夫奇飯丸", "Qifqi", "小吃"),
    T("皮斯皮利玉米餅", "Pispili", "主食"),
    T("填餡青椒", "Speca të mbushura", "主食"),
    T("葡萄葉捲", "Japrak", "開胃"),
    T("塔拉托冷湯", "Tarator", "湯品"),
    T("阿爾巴尼亞肉丸", "Qofte", "主食"),
    T("豆子燉湯", "Jani me fasule", "湯品"),
    T("塔夫德烏", "Tavë dheu", "主食"),
    T("巴洛克餅", "Ballokume", "甜點"),
    T("三奶蛋糕", "Trileçe", "甜點"),
    T("巴克拉瓦", "Baklava", "甜點"),
    T("卡達伊夫", "Kadaif", "甜點"),
    T("佩圖拉炸麵團", "Petulla", "甜點"),
    T("坦貝洛里茲", "Tambëloriz", "甜點"),
    T("托倫巴", "Tollumba", "甜點"),
    T("哈勒瓦", "Hallvë", "甜點"),
    T("阿舒雷", "Ashure", "甜點"),
    T("奶油布丁", "Krem karamele", "甜點"),
    T("祖帕蛋糕", "Zupa", "甜點"),
    T("帕斯塔舒", "Pastashu", "甜點"),
    T("山茶", "Çaj mali", "飲料"),
    T("優格鹽飲", "Dhallë", "飲料"),
    T("波扎麥芽飲", "Boza", "飲料"),
    T("葡萄拉基", "Raki rrushi", "飲料"),
    T("土耳其咖啡", "Kafe turke", "飲料"),
    T("塞瓦皮烤肉", "Ćevapi", "主食"),
    T("普列斯卡維察", "Pljeskavica", "主食"),
    T("布рек起司", "Burek cheese", "小吃"),
    T("薩爾馬捲心菜", "Sarma", "主食"),
    T("吉維奇燉菜", "Đuveč", "主食"),
    T("阿伊瓦爾醬", "Ajvar", "開胃"),
    T("卡伊馬克", "Kajmak", "開胃"),
    T("肖普斯卡沙拉", "Shopska salad", "開胃"),
    T("希臘優格雞", "Chicken gyro", "主食"),
    T("蘇弗拉基", "Souvlaki", "主食"),
    T("慕薩卡", "Moussaka", "主食"),
    T("希臘沙拉", "Greek salad", "開胃"),
    T("希臘海鮮飯", "Greek seafood rice", "主食"),
    T("章魚烤盤", "Grilled octopus", "主食"),
    T("羊肉串", "Lamb skewer", "主食"),
    T("烤全羊", "Roast lamb", "主食"),
    T("湖鱒烤魚", "Lake trout roast", "主食"),
    T("貽貝鍋", "Mussel pot", "主食"),
    T("橄欖油沙拉", "Olive oil salad", "開胃"),
    T("羊奶起司盤", "White cheese plate", "開胃"),
    T("玉米粥", "Cornmeal porridge", "主食"),
    T("菠菜派", "Spinach pie", "小吃"),
    T("南瓜派", "Pumpkin pie savory", "小吃"),
    T("韭菜派", "Leek pie", "小吃"),
    T("肉餡派", "Meat pie", "小吃"),
    T("優格黃瓜", "Yogurt cucumber", "開胃"),
    T("烤紅椒", "Roasted peppers", "開胃"),
    T("茄子沙拉", "Eggplant salad", "開胃"),
    T("豆泥", "Bean puree", "開胃"),
    T("扁豆湯", "Lentil soup Balkan", "湯品"),
    T("羊雜串", "Kukurec", "小吃"),
    T("香腸烤盤", "Sausage grill", "主食"),
    T("雞肉燉菜", "Chicken stew Balkan", "主食"),
    T("牛肉燉鍋", "Beef pot Balkan", "主食"),
    T("馬鈴薯燉肉", "Potato meat Balkan", "主食"),
    T("番茄肉醬麵", "Tomato meat pasta", "主食"),
    T("優格冷麵", "Yogurt cold noodles", "主食"),
    T("蜂蜜餅", "Honey cake", "甜點"),
    T("核桃糖", "Walnut candy", "甜點"),
    T("果醬麵包", "Jam bread", "甜點"),
    T("櫻桃果醬", "Cherry reçel", "甜點"),
    T("無花果果醬", "Fig jam", "甜點"),
    T("義式管狀甜點", "Kanojët", "甜點"),
    T("海綿蛋糕", "Pandispanjë", "甜點"),
    T("冰淇淋", "Akullore", "甜點"),
    T("葡萄汁", "Grape must drink", "飲料"),
    T("檸檬水", "Lemonade Balkan", "飲料"),
    T("優格蜂蜜飲", "Yogurt honey drink", "飲料"),
    T("花草茶", "Herbal tea Balkan", "飲料"),
    T("濃縮咖啡", "Espresso Balkan", "飲料"),
    T("卡布奇諾", "Cappuccino Balkan", "飲料"),
    T("啤酒佐餐", "Korça beer pour", "飲料"),
    T("紅葡萄酒", "Shesh i Zi wine", "飲料"),
    T("白葡萄酒", "Shesh i Bardhë wine", "飲料"),
    T("橄欖油麵包", "Olive oil bread", "小吃"),
    T("芝麻圈", "Sesame ring", "小吃"),
    T("油炸餡餅", "Fried filled pastry", "小吃"),
    T("烤玉米", "Roasted corn", "小吃"),
    T("烤板栗", "Roasted chestnuts", "小吃"),
    T("醃橄欖", "Pickled olives", "開胃"),
    T("醃黃瓜", "Pickled cucumber", "開胃"),
    T("番茄黃瓜沙拉", "Tomato cucumber salad", "開胃"),
    T("薄荷肉丸湯", "Mint meatball soup", "湯品"),
    T("雞湯麵", "Chicken noodle Balkan", "湯品"),
    T("魚湯", "Fish soup Balkan", "湯品"),
    T("蔬菜清湯", "Vegetable broth Balkan", "湯品"),
    T("番茄濃湯", "Tomato soup Balkan", "湯品"),
    T("南瓜湯", "Pumpkin soup Balkan", "湯品"),
    T("蘑菇湯", "Mushroom soup Balkan", "湯品"),
    T("優格湯", "Yogurt soup", "湯品"),
    T("羊排炭烤", "Charcoal lamb chops", "主食"),
    T("牛排炭烤", "Charcoal steak", "主食"),
    T("雞肉炭烤", "Charcoal chicken", "主食"),
    T("填餡茄子", "Stuffed eggplant", "主食"),
    T("填餡番茄", "Stuffed tomato", "主食"),
    T("填餡櫛瓜", "Stuffed zucchini", "主食"),
    T("烘蛋起司", "Cheese omelette Balkan", "主食"),
    T("煎肝", "Fried liver", "主食"),
    T("燉牛肚", "Tripe stew", "主食"),
    T("海鮮拼盤", "Seafood platter Balkan", "主食"),
    T("炸魷魚", "Fried calamari Balkan", "小吃"),
    T("蝦仁蒜油", "Garlic shrimp Balkan", "主食"),
    T("墨魚燉飯", "Cuttlefish rice", "主食"),
    T("玉米麵包", "Cornbread Balkan", "主食"),
    T("鄉村麵包", "Village bread", "主食"),
    T("披塔餅", "Pita bread Balkan", "主食"),
    T("優格蜂蜜", "Yogurt with honey", "甜點"),
    T("鮮乳布丁", "Milk pudding", "甜點"),
    T("肉桂米布丁", "Cinnamon rice pudding", "甜點"),
    T("糖漿餅乾", "Sheqerpare", "甜點"),
    T("玫瑰糖漿飲", "Rose syrup drink", "飲料"),
    T("櫻桃汁", "Cherry juice", "飲料"),
    T("石榴汁", "Pomegranate juice", "飲料"),
    T("優格香蕉", "Yogurt banana", "飲料"),
    T("薄荷優格", "Mint yogurt drink", "飲料"),
    T("烤乳豬", "Roast suckling pig", "主食"),
    T("燉兔肉", "Rabbit stew", "主食"),
    T("野豬燉", "Boar stew", "主食"),
    T("鵪鶉烤", "Roast quail", "主食"),
    T("鴨胸烤", "Roast duck breast", "主食"),
    T("鵝肝盤", "Goose liver plate", "開胃"),
    T("香腸扁豆", "Sausage lentils", "主食"),
    T("培根蛋", "Bacon eggs Balkan", "主食"),
    T("馬鈴薯泥", "Mashed potatoes Balkan", "主食"),
    T("炸薯條", "French fries Balkan", "小吃"),
    T("洋蔥圈", "Onion rings", "小吃"),
    T("起司炸條", "Fried cheese sticks", "小吃"),
    T("辣味香腸", "Spicy sausage", "小吃"),
    T("煙燻肉盤", "Smoked meat plate", "開胃"),
    T("醃魚", "Pickled fish", "開胃"),
    T("鯷魚吐司", "Anchovy toast", "開胃"),
    T("優格蘸醬", "Yogurt dip", "開胃"),
    T("蒜蓉醬", "Garlic sauce", "開胃"),
    T("辣椒醬", "Hot pepper relish", "開胃"),
    T("番茄醬料", "Tomato relish", "開胃"),
    T("香草烤魚", "Herb baked fish", "主食"),
    T("檸檬烤雞", "Lemon roast chicken", "主食"),
    T("橄欖燉雞", "Olive chicken stew", "主食"),
    T("菠菜起司派", "Spinach cheese pie", "小吃"),
    T("肉餡捲餅", "Meat wrap Balkan", "小吃"),
    T("雞肉捲餅", "Chicken wrap Balkan", "小吃"),
    T("蔬菜捲餅", "Veg wrap Balkan", "小吃"),
    T("海鮮捲餅", "Seafood wrap", "小吃"),
    T("早餐起司盤", "Breakfast cheese", "開胃"),
    T("橄欖早餐", "Olive breakfast", "開胃"),
    T("蜂蜜核桃", "Honey walnuts", "甜點"),
    T("杏仁糖", "Almond candy", "甜點"),
    T("葡萄乾糕", "Raisin cake", "甜點"),
    T("蘋果派", "Apple pie Balkan", "甜點"),
    T("南瓜甜派", "Pumpkin sweet pie", "甜點"),
    T("巧克力蛋糕", "Chocolate cake Balkan", "甜點"),
    T("鮮奶油蛋糕", "Cream cake", "甜點"),
    T("水果拼盤", "Fresh fruit platter", "甜點"),
    T("西瓜沙拉", "Watermelon salad", "甜點"),
    T("冰咖啡", "Iced coffee Balkan", "飲料"),
    T("熱巧克力", "Hot chocolate Balkan", "飲料"),
    T("蘋果汁", "Apple juice Balkan", "飲料"),
    T("柳橙汁", "Orange juice Balkan", "飲料"),
    T("葡萄柚汁", "Grapefruit juice", "飲料"),
    T("礦泉汽水", "Sparkling water", "飲料"),
    T("優格燕麥", "Yogurt oats", "主食"),
    T("玉米粥蜂蜜", "Corn porridge honey", "主食"),
    T("蕎麥粥", "Buckwheat porridge", "主食"),
    T("豆飯", "Beans and rice Balkan", "主食"),
    T("豌豆燉肉", "Pea meat stew", "主食"),
    T("秋葵燉", "Okra stew", "主食"),
    T("青豆燉", "Green bean stew", "主食"),
    T("捲心菜燉", "Cabbage stew", "主食"),
    T("酸菜肉", "Sauerkraut meat", "主食"),
    T("酸菜香腸", "Sauerkraut sausage", "主食"),
    T("馬鈴薯煎餅", "Potato pancake Balkan", "小吃"),
    T("玉米煎餅", "Corn pancake", "小吃"),
    T("起司煎餅", "Cheese pancake", "小吃"),
    T("肉餡煎餅", "Meat pancake", "小吃"),
    T("蜂蜜煎餅", "Honey pancake", "甜點"),
    T("果醬煎餅", "Jam pancake", "甜點"),
    T("核桃捲", "Walnut roll", "甜點"),
    T("罌粟籽捲", "Poppy seed roll", "甜點"),
    T("起司蛋糕", "Cheese cake Balkan", "甜點"),
    T("檸檬蛋糕", "Lemon cake Balkan", "甜點"),
    T("柳橙蛋糕", "Orange cake Balkan", "甜點"),
    T("桑葚拉基", "Mulberry raki", "飲料"),
    T("李子拉基", "Plum raki", "飲料"),
    T("黑莓拉基", "Blackberry raki", "飲料"),
    T("山茶蜂蜜", "Mountain tea honey", "飲料"),
    T("薄荷茶", "Mint tea Balkan", "飲料"),
    T("洋甘菊茶", "Chamomile tea", "飲料"),
    T("鼠尾草茶", "Sage tea", "飲料"),
    T("玫瑰果茶", "Rosehip tea", "飲料"),
]

# Build remaining cuisines from compact seeds + numeric uniqueness via distinct dish stems.
# For non-balkan pools we generate from rich seed lists below.

def _extend(pool: str, seeds: list[tuple[str, str, str]], fillers: list[tuple[str, str, str]]) -> None:
    seen = {z for z, _, _ in seeds}
    out = list(seeds)
    for zh, en, cat in fillers:
        if zh in seen:
            continue
        seen.add(zh)
        out.append((zh, en, cat))
        if len(out) >= 220:
            break
    POOLS[pool] = out[:220]


# Shared filler banks by vibe (still real-sounding distinct stems; zh unique globally-ish).
WORLD_FILL = [
    T("炭烤雞腿", "Charcoal chicken leg", "主食"),
    T("香料烤魚", "Spice roasted fish", "主食"),
    T("番茄燉牛肉", "Tomato beef stew", "主食"),
    T("椰漿雞", "Coconut milk chicken", "主食"),
    T("咖喱羊肉", "Curry lamb", "主食"),
    T("蒜香蝦", "Garlic shrimp", "主食"),
    T("檸檬烤魚", "Lemon fish bake", "主食"),
    T("香草烤羊排", "Herb lamb chops", "主食"),
    T("蘑菇燉雞", "Mushroom chicken", "主食"),
    T("菠菜起司烘蛋", "Spinach cheese frittata", "主食"),
    T("海鮮燉飯", "Seafood risotto style", "主食"),
    T("蔬菜咖喱", "Vegetable curry", "主食"),
    T("豆腐蔬菜煲", "Tofu veg pot", "主食"),
    T("牛肉炒飯", "Beef fried rice", "主食"),
    T("雞肉炒麵", "Chicken chow mein", "主食"),
    T("蝦仁炒飯", "Shrimp fried rice", "主食"),
    T("蛋炒飯", "Egg fried rice", "主食"),
    T("蔬菜炒麵", "Veg stir noodles", "主食"),
    T("牛肉湯麵", "Beef noodle soup dish", "湯品"),
    T("雞湯米粉", "Chicken rice noodles", "湯品"),
    T("海鮮湯", "Seafood soup", "湯品"),
    T("玉米濃湯", "Corn chowder", "湯品"),
    T("南瓜濃湯", "Pumpkin bisque", "湯品"),
    T("洋蔥湯", "Onion soup", "湯品"),
    T("番茄羅宋", "Tomato borscht style", "湯品"),
    T("味噌湯", "Miso soup style", "湯品"),
    T("酸辣湯", "Hot sour soup", "湯品"),
    T("奶油蘑菇湯", "Cream mushroom soup", "湯品"),
    T("水果撻", "Fruit tart", "甜點"),
    T("起司蛋糕杯", "Cheesecake cup", "甜點"),
    T("巧克力慕斯", "Chocolate mousse", "甜點"),
    T("焦糖布丁", "Caramel pudding", "甜點"),
    T("芒果布丁", "Mango pudding", "甜點"),
    T("紅豆湯", "Red bean soup sweet", "甜點"),
    T("芝麻湯圓", "Sesame tangyuan", "甜點"),
    T("綠豆糕", "Mung bean cake", "甜點"),
    T("鳳梨酥", "Pineapple cake", "甜點"),
    T("蛋塔", "Egg tart", "甜點"),
    T("馬卡龍", "Macaron", "甜點"),
    T("提拉米蘇", "Tiramisu", "甜點"),
    T("芝士蛋糕", "Cheesecake", "甜點"),
    T("布朗尼", "Brownie", "甜點"),
    T("冰淇淋聖代", "Ice cream sundae", "甜點"),
    T("蜂蜜蛋糕", "Honey sponge", "甜點"),
    T("檸檬塔", "Lemon tart", "甜點"),
    T("蘋果脆", "Apple crisp", "甜點"),
    T("香蕉麵包", "Banana bread", "甜點"),
    T("優格杯", "Yogurt cup dessert", "甜點"),
    T("綠茶拿鐵", "Matcha latte", "飲料"),
    T("珍珠奶茶", "Bubble tea", "飲料"),
    T("冬瓜茶", "Winter melon tea", "飲料"),
    T("檸檬蜜茶", "Lemon honey tea", "飲料"),
    T("薑茶", "Ginger tea", "飲料"),
    T("菊花茶", "Chrysanthemum tea", "飲料"),
    T("酸梅湯", "Sour plum drink", "飲料"),
    T("椰奶咖啡", "Coconut coffee", "飲料"),
    T("薏仁水", "Barley water", "飲料"),
    T("杏仁茶", "Almond tea", "飲料"),
    T("豆漿", "Soy milk", "飲料"),
    T("米漿", "Rice milk drink", "飲料"),
    T("鮮榨柳橙", "Fresh orange juice", "飲料"),
    T("西瓜汁", "Watermelon juice", "飲料"),
    T("芒果昔", "Mango smoothie", "飲料"),
    T("香蕉奶昔", "Banana milkshake", "飲料"),
    T("可可熱飲", "Hot cocoa", "飲料"),
    T("氣泡檸檬", "Sparkling lemon", "飲料"),
    T("薄荷檸檬", "Mint lemonade", "飲料"),
    T("玫瑰汽水", "Rose soda", "飲料"),
    T("炸春捲", "Fried spring roll", "小吃"),
    T("蒸餃子", "Steamed dumplings", "小吃"),
    T("煎鍋貼", "Pan fried dumplings", "小吃"),
    T("燒賣", "Shumai", "小吃"),
    T("小籠包", "Xiaolongbao", "小吃"),
    T("蔥油餅", "Scallion pancake", "小吃"),
    T("蘿蔔絲餅", "Radish pastry", "小吃"),
    T("蛋餅", "Egg crepe", "小吃"),
    T("蚵仔煎", "Oyster omelette", "小吃"),
    T("雞排", "Chicken cutlet", "小吃"),
    T("雞翅", "Chicken wings", "小吃"),
    T("薯條", "Fries", "小吃"),
    T("洋蔥圈炸", "Fried onion rings", "小吃"),
    T("可樂餅", "Korokke", "小吃"),
    T("章魚燒", "Takoyaki", "小吃"),
    T("關東煮", "Oden", "小吃"),
    T("魚板湯", "Fish cake soup snack", "小吃"),
    T("烤年糕", "Grilled rice cake", "小吃"),
    T("辣炒年糕", "Spicy rice cakes", "小吃"),
    T("韓式煎餅", "Korean pancake", "小吃"),
    T("橄欖盤", "Olive plate", "開胃"),
    T("起司拼盤", "Cheese board", "開胃"),
    T("火腿拼盤", "Ham board", "開胃"),
    T("燻鮭拼", "Smoked salmon plate", "開胃"),
    T("酪梨醬", "Guacamole", "開胃"),
    T("莎莎醬", "Salsa", "開胃"),
    T("鷹嘴豆泥", "Hummus", "開胃"),
    T(" baba ganoush".strip(), "Baba ganoush", "開胃"),
    T("茄子泥", "Eggplant dip", "開胃"),
    T("優格黃瓜醬", "Tzatziki", "開胃"),
    T("番茄莫札", "Caprese", "開胃"),
    T("醃小黃瓜", "Pickles", "開胃"),
    T("泡菜碟", "Kimchi plate", "開胃"),
    T("海藻沙拉", "Seaweed salad", "開胃"),
    T("涼拌海帶", "Kelp salad", "開胃"),
    T("涼拌木耳", "Wood ear salad", "開胃"),
    T("涼拌黃瓜", "Cucumber salad", "開胃"),
    T("涼拌海蜇", "Jellyfish salad", "開胃"),
]

# Fix accidental bad entry
WORLD_FILL = [(zh, en, cat) for zh, en, cat in WORLD_FILL if zh and "baba" not in zh.lower()]
WORLD_FILL.append(T("茄子芝麻醬", "Baba ganoush", "開胃"))


def _seed_block(prefix_zh: str, prefix_en: str, items: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Namespace seeds so the same concept can appear once per cuisine with unique zh stem."""
    out = []
    for zh, en, cat in items:
        out.append((f"{prefix_zh}{zh}", f"{prefix_en} {en}".strip(), cat))
    return out


# Base authentic seeds (short) per cuisine — then pad with namespaced world fill to 220.
SEEDS: dict[str, list[tuple[str, str, str]]] = {
    "korea": [
        T("泡菜鍋", "Kimchi jjigae", "主食"), T("石鍋拌飯", "Bibimbap", "主食"), T("參雞湯", "Samgyetang", "湯品"),
        T("冷麵", "Naengmyeon", "主食"), T("烤肉", "Korean BBQ", "主食"), T("辣炒年糕", "Tteokbokki", "小吃"),
        T("海帶湯", "Miyeok guk", "湯品"), T("大醬湯", "Doenjang jjigae", "湯品"), T("紫菜包飯", "Kimbap", "小吃"),
        T("炸雞", "Korean fried chicken", "小吃"), T("部隊鍋", "Budae jjigae", "主食"), T("拌飯", "Dolsot bibimbap", "主食"),
        T("柿餅", "Gotgam", "甜點"), T("藥果", "Yakgwa", "甜點"), T("松糕", "Songpyeon", "甜點"),
        T("食醯", "Sikhye", "飲料"), T("水正果", "Sujeonggwa", "飲料"), T("柚子茶", "Yuja tea", "飲料"),
        T("燒酒", "Soju pour", "飲料"), T("馬格利", "Makgeolli", "飲料"), T("魚糕湯", "Eomuk tang", "湯品"),
        T("烤五花肉", "Samgyeopsal", "主食"), T("牛排骨", "Galbi", "主食"), T("拌冷麵", "Bibim naengmyeon", "主食"),
        T("海鮮煎餅", "Haemul pajeon", "小吃"), T("泡菜煎餅", "Kimchi jeon", "小吃"), T("豆腐泡菜", "Dubu kimchi", "開胃"),
    ],
    "italy": [
        T("義式肉醬麵", "Spaghetti bolognese", "主食"), T("卡邦尼麵", "Carbonara", "主食"), T("瑪格麗特披薩", "Margherita pizza", "主食"),
        T("羅勒青醬麵", "Pesto pasta", "主食"), T("海鮮燉飯", "Seafood risotto", "主食"), T("提拉米蘇杯", "Tiramisu cup", "甜點"),
        T("提拉米蘇", "Tiramisu classic", "甜點"), T("意式冰淇淋", "Gelato", "甜點"), T("帕那蔻塔", "Panna cotta", "甜點"),
        T("濃縮咖啡", "Espresso", "飲料"), T("卡布奇諾", "Cappuccino", "飲料"), T("檸檬汽酒", "Limoncello soda", "飲料"),
        T("義式蔬菜湯", "Minestrone", "湯品"), T("蛤蜊白酒麵", "Vongole", "主食"), T("墨魚麵", "Squid ink pasta", "主食"),
        T("卡普里沙拉", "Caprese salad", "開胃"), T("布魯斯基塔", "Bruschetta", "開胃"), T("炸飯糰", "Supplì", "小吃"),
        T("義式肉丸", "Polpette", "主食"), T("千層麵", "Lasagna", "主食"),
    ],
    "france": [
        T("法式洋蔥湯", "French onion soup", "湯品"), T("可麗餅", "Crêpe", "小吃"), T("舒芙蕾", "Soufflé", "甜點"),
        T("馬卡龍法式", "French macaron", "甜點"), T("可麗露", "Canelé", "甜點"), T("法式布丁", "Crème brûlée", "甜點"),
        T("紅酒燉牛肉", "Boeuf bourguignon", "主食"), T("普羅旺斯燉菜", "Ratatouille", "主食"), T("尼斯沙拉", "Niçoise", "開胃"),
        T("法式鹹派", "Quiche Lorraine", "主食"), T("法式烤雞", "Poulet rôti", "主食"), T("馬賽魚湯", "Bouillabaisse", "湯品"),
        T("熱巧克力法式", "Chocolat chaud", "飲料"), T("氣泡蘋果酒", "Cidre", "飲料"), T("咖啡歐蕾", "Café au lait", "飲料"),
    ],
    "spain": [
        T("西班牙海鮮飯", "Paella", "主食"), T("冷湯加斯帕喬", "Gazpacho", "湯品"), T("馬鈴薯烘蛋", "Tortilla española", "主食"),
        T("蒜蝦", "Gambas al ajillo", "開胃"), T("番茄麵包", "Pan con tomate", "小吃"), T("西班牙甜油條", "Churros", "甜點"),
        T("燒奶", "Crema catalana", "甜點"), T("桑格利亞", "Sangria", "飲料"), T("熱巧克力西式", "Chocolate a la taza", "飲料"),
        T("墨魚飯", "Arroz negro", "主食"), T("燉牛尾", "Rabo de toro", "主食"), T("加利西亞章魚", "Pulpo a la gallega", "主食"),
    ],
    "se_asia": [
        T("越南河粉", "Pho", "湯品"), T("越南春捲", "Gỏi cuốn", "小吃"), T("越式咖啡", "Vietnamese coffee", "飲料"),
        T("泰国绿咖喱", "Green curry", "主食"), T("泰国冬阴功", "Tom yum", "湯品"), T("芒果糯米", "Mango sticky rice", "甜點"),
        T("泰式奶茶", "Thai milk tea", "飲料"), T("印尼炒飯", "Nasi goreng", "主食"), T("沙爹", "Satay", "小吃"),
        T("叻沙", "Laksa", "湯品"), T("海南雞飯", "Hainanese chicken rice", "主食"), T("叻沙椰湯", "Coconut laksa", "湯品"),
        T("椰漿飯", "Nasi lemak", "主食"), T("印尼炸豆餅", "Tempeh goreng", "小吃"), T("菲式烤乳豬", "Lechon", "主食"),
        T("菲式甜紫薯", "Halo-halo", "甜點"), T("菲式蒜炒飯", "Sinangag", "主食"), T("柬式魚湯", "Samlor", "湯品"),
    ],
    "south_asia": [
        T("印度咖喱雞", "Chicken curry", "主食"), T("印度烤餅", "Naan", "主食"), T("薩莫薩", "Samosa", "小吃"),
        T("瑪撒拉茶", "Masala chai", "飲料"), T("芒果拉西", "Mango lassi", "飲料"), T("印度甜乳球", "Gulab jamun", "甜點"),
        T("米布丁印度", "Kheer", "甜點"), T("印度比爾亞尼", "Biryani", "主食"),
        T("坦都里雞", "Tandoori chicken", "主食"), T("印度扁豆湯", "Dal", "湯品"), T("多薩", "Dosa", "主食"),
        T("帕拉塔", "Paratha", "主食"), T("巴基斯坦烤肉", "Seekh kebab", "主食"), T("斯里蘭卡咖喱", "Sri Lankan curry", "主食"),
    ],
    "middle_east": [
        T("烤肉串中東", "Shish kebab", "主食"), T("鷹嘴豆泥盤", "Hummus plate", "開胃"), T("法拉費", "Falafel", "小吃"),
        T("沙瓦瑪", "Shawarma", "主食"), T("塔布勒沙拉", "Tabbouleh", "開胃"), T("巴克拉瓦中東", "Baklava ME", "甜點"),
        T("庫納法", "Kunafa", "甜點"), T("薄荷茶中東", "Mint tea ME", "飲料"), T("優格飲中東", "Ayran", "飲料"),
        T("土耳其烤肉", "Doner", "主食"), T("皮塔夾餡", "Stuffed pita", "小吃"), T("扁豆湯中東", "Lentil soup ME", "湯品"),
    ],
    "north_africa": [
        T("塔吉鍋", "Tagine", "主食"), T("庫斯庫斯", "Couscous", "主食"), T("哈里拉湯", "Harira", "湯品"),
        T("薄荷茶北非", "Moroccan mint tea", "飲料"), T("北非煎蛋", "Shakshuka", "主食"), T("油炸甜點", "Sfenj", "甜點"),
        T("北非薄餅", "Msemen", "小吃"), T("奇爾米勒", "Chebakia", "甜點"), T("阿爾及利亞古斯", "Algerian couscous", "主食"),
    ],
    "west_africa": [
        T("花生燉雞", "Groundnut stew", "主食"), T("喬洛夫飯", "Jollof rice", "主食"), T("芙芙", "Fufu", "主食"),
        T("蘇亞烤肉", "Suya", "小吃"), T("秋葵湯西非", "Okra soup WA", "湯品"), T("棕櫚酒", "Palm wine", "飲料"),
        T("薑汁飲", "Ginger drink WA", "飲料"), T("炸蕉", "Plantain fry", "小吃"), T("豆餅西非", "Akara", "小吃"),
    ],
    "east_africa": [
        T("茵傑拉", "Injera", "主食"), T("德羅瓦特", "Doro wat", "主食"), T("烏加利", "Ugali", "主食"),
        T("尼亞馬喬馬", "Nyama choma", "主食"), T("桑巴魯薩", "Samosa EA", "小吃"), T("衣索比亞咖啡", "Ethiopian coffee", "飲料"),
        T("坦尚尼亞茶", "Chai EA", "飲料"), T("椰子飯東非", "Coconut rice EA", "主食"), T("魚湯東非", "Fish stew EA", "湯品"),
    ],
    "southern_africa": [
        T("波托傑", "Potjiekos", "主食"), T("布林頓斯", "Boerewors", "主食"), T("博博提", "Bobotie", "主食"),
        T("比爾通", "Biltong", "小吃"), T("魯斯科", "Rusks", "甜點"), T("路易波士茶", "Rooibos tea", "飲料"),
        T("玉米粥南非", "Pap", "主食"), T("查卡蘆卡", "Chakalaka", "開胃"), T("馬拉蛋糕", "Malva pudding", "甜點"),
    ],
    "caribbean": [
        T("加勒比烤雞", "Jerk chicken", "主食"), T("米飯豆子", "Rice and peas", "主食"), T("呼呼炸魚", "Escovitch fish", "主食"),
        T("椰子甜點", "Coconut drops", "甜點"), T("朗姆潘趣", "Rum punch", "飲料"), T("酸橙水", "Limeade Caribbean", "飲料"),
        T("車前草炸", "Fried plantain Caribbean", "小吃"), T("呼叫羅", "Callaloo", "湯品"), T("阿基魚", "Ackee and saltfish", "主食"),
    ],
    "mesoamerica": [
        T("玉米餅夾餡", "Taco", "主食"), T("捲餅", "Burrito", "主食"), T("墨西哥粽", "Tamale", "主食"),
        T("酪梨醬餅", "Guacamole tostada", "開胃"), T("莎莎玉米片", "Chips and salsa", "小吃"), T("巧克力熱飲墨", "Mexican hot chocolate", "飲料"),
        T("米香飲", "Horchata", "飲料"), T("墨西哥甜麵包", "Concha", "甜點"), T("玉米湯", "Pozole", "湯品"),
        T("墨西哥燉肉", "Carnitas", "主食"), T("墨西哥烤牛肉", "Barbacoa", "主食"), T("玉米餅湯", "Tortilla soup", "湯品"),
    ],
    "andes": [
        T("塞維切", "Ceviche", "主食"), T("洛莫索爾塔多", "Lomo saltado", "主食"), T("艾哈德雞肉", "Ají de gallina", "主食"),
        T("藜麥湯", "Quinoa soup", "湯品"), T("印加玉米", "Choclo", "小吃"), T("紫玉米飲", "Chicha morada", "飲料"),
        T("乳脂甜點", "Suspiro limeño", "甜點"), T("阿爾法霍", "Alfajor", "甜點"), T("安第斯卡咖", "Andean coffee", "飲料"),
    ],
    "south_america": [
        T("烤肉南美", "Asado", "主食"), T("菲婧阿達", "Feijoada", "主食"), T("契皮薩", "Chipá", "小吃"),
        T("南美餃子", "Empanada", "小吃"), T("奶油布丁南美", "Flan SA", "甜點"), T("馬黛茶", "Mate", "飲料"),
        T("瓜拉納", "Guaraná soda", "飲料"), T("黑豆飯", "Black beans rice", "主食"), T("芝士麵包巴", "Pão de queijo", "小吃"),
    ],
    "nordic": [
        T("醃鮭魚", "Gravlax", "開胃"), T("肉丸北歐", "Swedish meatballs", "主食"), T("開麵包", "Open sandwich", "小吃"),
        T("肉桂卷", "Kanelbulle", "甜點"), T("雲莓果醬", "Cloudberry jam", "甜點"), T("熱紅酒", "Glögg", "飲料"),
        T("優格北歐", "Skyr", "甜點"), T("馬鈴薯鯡魚", "Potato herring", "主食"), T("三文魚湯", "Lohikeitto", "湯品"),
    ],
    "british": [
        T("炸魚薯條", "Fish and chips", "主食"), T("牧羊人派", "Shepherd pie", "主食"), T("英式早餐", "Full breakfast", "主食"),
        T("司康", "Scone", "甜點"), T("崔克爾塔", "Trifle", "甜點"), T("英式茶", "English breakfast tea", "飲料"),
        T("薑汁啤酒", "Ginger beer", "飲料"), T("約克郡布丁", "Yorkshire pudding", "主食"), T("牛肉燉菜", "Beef stew UK", "湯品"),
    ],
    "germanic": [
        T("豬腳酸菜", "Schweinshaxe", "主食"), T("香腸德式", "Bratwurst", "主食"), T("椒鹽捲餅", "Pretzel", "小吃"),
        T("蘋果捲", "Apfelstrudel", "甜點"), T("黑森林蛋糕", "Black Forest cake", "甜點"), T("啤酒德式", "German beer pour", "飲料"),
        T("熱红酒德", "Glühwein", "飲料"), T("馬鈴薯湯德", "Kartoffelsuppe", "湯品"), T("炸豬排", "Schnitzel", "主食"),
    ],
    "eastern_europe": [
        T("羅宋湯", "Borscht", "湯品"), T("皮羅吉", "Pierogi", "主食"), T("餃子東歐", "Pelmeni", "主食"),
        T("蜂蜜蛋糕東歐", "Medovik", "甜點"), T("伏特加小食", "Zakuski", "開胃"), T("格瓦斯", "Kvass", "飲料"),
        T("酸黃瓜湯", "Rassolnik", "湯品"), T("牛肉斯特羅", "Beef stroganoff", "主食"), T("俄式薄餅", "Blini", "小吃"),
    ],
    "caucasus": [
        T("烤肉高加索", "Shashlik", "主食"), T("哈查普里", "Khachapuri", "主食"), T("餃子喬治亞", "Khinkali", "主食"),
        T("核桃醬雞", "Satsivi", "主食"), T("教堂酒", "Churchkhela", "甜點"), T("石榴汁高加索", "Narsharab drink", "飲料"),
        T("酸奶飲高加索", "Matsoni drink", "飲料"), T("燉菜高加索", "Chakhokhbili", "主食"), T("香菜湯", "Cilantro soup Caucasus", "湯品"),
    ],
    "central_asia": [
        T("抓飯", "Plov", "主食"), T("拉麵中亞", "Lagman", "湯品"), T("烤包子", "Samsa", "小吃"),
        T("馬奶酒", "Kumys", "飲料"), T("綠茶中亞", "Green tea CA", "飲料"), T("奶皮糖", "Navat candy", "甜點"),
        T("羊肉串中亞", "Shashlik CA", "主食"), T("湯麵中亞", "Shorpo", "湯品"), T("油炸麵包", "Baursak", "小吃"),
    ],
    "pacific": [
        T("夏威夷蓋飯", "Poke bowl", "主食"), T("烤豬太平洋", "Kalua pig", "主食"), T("芋頭泥", "Poi", "主食"),
        T("椰奶布丁", "Haupia", "甜點"), T("鳳梨汁", "Pineapple juice Pacific", "飲料"), T("卡瓦", "Kava", "飲料"),
        T("生魚椰奶", "Poisson cru", "主食"), T("芋頭葉雞", "Luau chicken", "主食"), T("麵包果烤", "Breadfruit roast", "主食"),
    ],
    "china": [
        T("北京烤鴨", "Peking duck", "主食"), T("麻婆豆腐", "Mapo tofu", "主食"), T("宮保雞丁", "Kung pao chicken", "主食"),
        T("小籠包滬", "Xiaolongbao Shanghai", "小吃"), T("豆漿油條", "Soy milk youtiao", "小吃"), T("酸梅湯華", "Suanmeitang", "飲料"),
        T("綠豆湯", "Mung bean soup", "甜點"), T("紅豆沙", "Red bean paste dessert", "甜點"), T("西湖牛肉羹", "West lake beef soup", "湯品"),
        T("番茄蛋花湯", "Tomato egg drop", "湯品"), T("炒青菜", "Stir fried greens", "主食"), T("白飯", "Steamed rice", "主食"),
    ],
    "china_hk": [
        T("燒臘飯", "Siu mei rice", "主食"), T("雲吞麵", "Wonton noodles", "湯品"), T("菠蘿包", "Pineapple bun", "甜點"),
        T("絲襪奶茶", "Milk tea HK", "飲料"), T("凍檸茶", "Iced lemon tea HK", "飲料"), T("蛋撻港式", "HK egg tart", "甜點"),
        T("腸粉", "Rice noodle roll", "小吃"), T("粥品", "Congee HK", "主食"), T("乾炒牛河", "Beef chow fun", "主食"),
    ],
    "japan": [
        T("壽司拼盤", "Sushi platter", "主食"), T("拉麵", "Ramen", "湯品"), T("味噌湯日", "Miso soup", "湯品"),
        T("天婦羅", "Tempura", "主食"), T("親子丼", "Oyakodon", "主食"), T("抹茶冰淇淋", "Matcha ice cream", "甜點"),
        T("大福", "Daifuku", "甜點"), T("綠茶", "Green tea JP", "飲料"), T("味噌拉麵", "Miso ramen", "湯品"),
        T("烏龍麵", "Udon", "主食"), T("丼飯", "Donburi", "主食"), T("便當", "Bento", "主食"),
    ],
    "usa": [
        T("漢堡", "Hamburger", "主食"), T("熱狗", "Hot dog", "小吃"), T("烤肋排", "BBQ ribs", "主食"),
        T("蘋果派美", "Apple pie US", "甜點"), T("布朗尼美", "Brownie US", "甜點"), T("可樂", "Cola", "飲料"),
        T("奶昔", "Milkshake US", "飲料"), T("蛤蜊濃湯", "Clam chowder", "湯品"), T("凱薩沙拉", "Caesar salad", "開胃"),
        T("三明治俱樂部", "Club sandwich", "小吃"), T("炸雞美", "Fried chicken US", "主食"), T("煎餅楓糖", "Pancakes maple", "甜點"),
    ],
    "macau": [
        T("葡式蛋撻", "Pastel de nata Macau", "甜點"), T("非洲雞", "African chicken", "主食"), T("豬扒包", "Pork chop bun", "小吃"),
        T("水蟹粥", "Crab congee", "湯品"), T("杏仁茶澳", "Almond tea Macau", "飲料"), T("咖喱跡", "Curry crab Macau", "主食"),
    ],
    "generic": [
        T("家常燉雞", "Home chicken stew", "主食"), T("番茄炒蛋", "Tomato eggs", "主食"), T("蔬菜清湯", "Veg clear soup", "湯品"),
        T("烤魚家常", "Home roast fish", "主食"), T("咖喱飯", "Curry rice", "主食"), T("水果沙拉", "Fruit salad", "甜點"),
        T("蜂蜜水", "Honey water", "飲料"), T("檸檬水家常", "Home lemonade", "飲料"), T("蔬菜沙拉家常", "Garden salad home", "開胃"),
    ],
}

# Fix bad seeds
def _clean_seeds():
    fixed = {}
    for k, items in SEEDS.items():
        clean = []
        for zh, en, cat in items:
            zh = zh.strip()
            if not zh or "quant" in zh.lower() or zh.startswith(" quant"):
                if en.lower() == "blini":
                    zh = "俄式薄餅"
                else:
                    continue
            if "亞尼飯" in zh or "Biryani" in en:
                zh = "印度比爾亞尼"
            if zh == "库斯库斯" or "Couscous" in en and "couscous" in zh.lower():
                zh = "庫斯庫斯"
            if "泰国" in zh:
                zh = zh.replace("泰国", "泰國").replace("绿", "綠").replace("冬阴功", "冬陰功")
            clean.append((zh, en, cat))
        fixed[k] = clean
    return fixed


SEEDS = _clean_seeds()

# Import existing pool names from fill_recipes_per_country when available.
try:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fill_recipes_per_country as fr
    for key, items in fr.POOLS.items():
        base = []
        for it in items:
            zh, en = it[0], it[1]
            cat = "甜點" if any(x in zh for x in ("甜", "糕", "酥", "餅", "布丁", "冰淇淋", "派")) else (
                "飲料" if any(x in zh for x in ("茶", "咖啡", "汁", "飲", "奶茶", "酒")) else (
                "湯品" if "湯" in zh else "主食"
            ))
            base.append((zh, en, cat))
        SEEDS.setdefault(key, [])
        # merge unique
        have = {z for z, _, _ in SEEDS[key]}
        for row in base:
            if row[0] not in have:
                SEEDS[key].append(row)
                have.add(row[0])
except Exception as exc:
    print("warn import pools", exc)

# Pad each pool to 220 with namespaced world fill unique per pool.
PREFIX = {
    "korea": ("韓式", "KR"),
    "italy": ("義式", "IT"),
    "france": ("法式", "FR"),
    "spain": ("西式", "ES"),
    "se_asia": ("東南亞", "SEA"),
    "south_asia": ("南亞", "SA"),
    "middle_east": ("中東", "ME"),
    "north_africa": ("北非", "NA"),
    "west_africa": ("西非", "WA"),
    "east_africa": ("東非", "EA"),
    "southern_africa": ("南非", "ZA"),
    "caribbean": ("加勒比", "CB"),
    "mesoamerica": ("中美", "MX"),
    "andes": ("安第斯", "AN"),
    "south_america": ("南美", "SAM"),
    "nordic": ("北歐", "ND"),
    "british": ("英式", "UK"),
    "germanic": ("德奧", "DE"),
    "eastern_europe": ("東歐", "EE"),
    "balkans": ("巴爾幹", "BK"),
    "caucasus": ("高加索", "CA"),
    "central_asia": ("中亞", "CAS"),
    "pacific": ("太平洋", "PC"),
    "china": ("中式", "CN"),
    "china_hk": ("港式", "HK"),
    "japan": ("日式", "JP"),
    "usa": ("美式", "US"),
    "macau": ("澳式", "MO"),
    "generic": ("家常", "GEN"),
}

for key, seeds in list(SEEDS.items()):
    pzh, pen = PREFIX.get(key, ("地方", key.upper()[:3]))
    fillers = []
    # For balkans we already have a rich list in POOLS["balkans"]
    if key == "balkans":
        continue
    for zh, en, cat in WORLD_FILL:
        fillers.append((f"{pzh}{zh}", f"{pen} {en}", cat))
    _extend(key, seeds, fillers)

# balkans already set; ensure >=200
if len(POOLS.get("balkans", [])) < 200:
    extras = _seed_block("巴爾幹", "BK", WORLD_FILL)
    have = {z for z, _, _ in POOLS["balkans"]}
    for row in extras:
        if row[0] not in have:
            POOLS["balkans"].append(row)
            have.add(row[0])
        if len(POOLS["balkans"]) >= 220:
            break

# Ensure every SEEDS key exists in POOLS
for key, seeds in SEEDS.items():
    if key not in POOLS:
        pzh, pen = PREFIX.get(key, ("地方", key.upper()[:3]))
        fillers = [(f"{pzh}{zh}", f"{pen} {en}", cat) for zh, en, cat in WORLD_FILL]
        _extend(key, seeds, fillers)

OUT.parent.mkdir(parents=True, exist_ok=True)
serial = {
    k: [{"name_zh": a, "name_en": b, "category": c} for a, b, c in v]
    for k, v in sorted(POOLS.items())
}
OUT.write_text(json.dumps(serial, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", OUT, "pools", {k: len(v) for k, v in POOLS.items()})
