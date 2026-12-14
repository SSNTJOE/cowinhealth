# 色溫校正拍攝協議（PC / 手機）

目標：同一張臉／同一條舌，在 **冷白 6500K → 日光 4200K → 暖白 2700K** 下各拍一輪，先讓同相機三種色溫判斷對齊，再對齊 PC vs 手機。  
**本階段只記錄，不改判斷演算法、不發明校正係數。**

## 你每拍之前要說出口

格式：`相機 + 色溫`

- `PC 6500`（冷白）
- `PC 4200`（日光）← 下一輪
- `PC 2700`（暖白）
- 之後：`手機 6500` / `手機 4200` / `手機 2700`

## 怎麼拍（同一張臉／同一條舌）

1. 燈具色溫先調到該檔（6500 / 4200 / 2700），其餘盡量不變（距離、角度、背景）。
2. **臉**：正對鏡頭、光線打在臉上、不要大面積陰影；用網站／App 臉框拍一張。
3. **舌**：伸出舌頭對準舌框，含舌質＋舌苔；同一輪內臉、舌各至少成功一張。
4. 同一色溫檔拍完再說下一個 Kelvin；不要混燈。

## 我們會比什麼

比較表欄位（`docs/color-temp-calib-log.csv` + `.jsonl`）：

| 欄位 | 含義 |
|------|------|
| `camera_kind` | `pc` 或 `phone` |
| `kelvin_announced` | 你宣布的燈色溫（6500/4200/2700） |
| `modality` | `face` / `tongue` / `coating` |
| `judgment_*` | 臉色／舌質／舌苔文字判斷 |
| `L,a_star,b_star` / `rgb_hex` | 原始 Lab／RGB（有就記） |
| `cct_estimated` / `cct_raw` | 演算法自動估的色溫（不是你宣布的燈溫） |

寫入指令（伺服器已有紀錄時）：

```powershell
python scripts/color_temp_capture_log.py from-db --camera pc --kelvin 6500
python scripts/color_temp_capture_log.py from-db --camera pc --kelvin 4200
python scripts/color_temp_capture_log.py from-db --camera pc --kelvin 2700
```

係數擬合：`fit_micro_adjustments` 在三檔同相機齊之前 **固定回傳等待**，不會發明係數。

## 驗證輪（verify round）

微調係數已擬合後，可再對 **PC／手機 × 6500／4200／2700** 各拍一輪覆核：

1. 拍前宣布：`PC 6500`（或 `手機 4200` 等）→ 臉＋舌拍完說 **拍攝完畢**。
2. 我們寫入 `docs/color-temp-verify-log.csv`（不污染校正基線表）。
3. 對照：同一相機同 Kelvin 的基線 Lab、套用 micro-adjust 後相對 **PC 4200** 的 ΔL/Δa\*/Δb\*／ΔE。
4. **預設不改係數**；僅當非干擾模態的調整後 ΔE 明顯偏大才提示考慮重擬合。巧克力等食物染色舌會標 confounder，比對優先臉／苔。

```powershell
python tools/_verify_color_temp_round.py --camera pc --kelvin 6500
python tools/_verify_color_temp_round.py --camera phone --kelvin 4200 --polls 24
```

## 現有程式路徑（只讀對照）

- 判斷：`app/analysis.py`（`inspect_image` / face·tongue Lab、coating）
- 線上 EWMA：`app/color_calib_online.py`（MySQL `color_calib_samples` / `color_calib_state`）
- 裝置照明補償：`app/lighting_calib.py`
- 捕捉表：`app/color_temp_capture.py` + `scripts/color_temp_capture_log.py`
