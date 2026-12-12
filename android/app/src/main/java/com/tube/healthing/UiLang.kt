package com.tube.healthing

import android.content.Context

object UiLang {
    /** camelCase / mixed UiLang key → Android resource name (snake_case). */
    fun resourceName(key: String): String {
        val snake = key.replace(Regex("([a-z0-9])([A-Z])"), "$1_$2")
            .replace('-', '_')
            .lowercase()
            .replace(Regex("[^a-z0-9_]"), "_")
        return if (snake.isNotEmpty() && snake[0].isDigit()) "n_$snake" else snake
    }

    private val packs: Map<String, Map<String, String>> = mapOf(
        "zh" to mapOf(
            "appSub" to "與網站共用同一 MySQL：帳號、檢測、食譜皆同步。教學示範，非診斷。",
            "langLabel" to "語言",
            "serverHint" to "http://192.168.66.30:8000",
            "serverNote" to "手機請填電腦 Wi‑Fi 真實 IPv4（現網常見 http://192.168.66.30:8000；PC 執行 ipconfig 確認）。模擬器用 http://10.0.2.2:8000。須同一 Wi‑Fi；uvicorn 綁 0.0.0.0:8000；防火牆放行 TCP 8000。",
            "serverApply" to "套用",
            "password" to "密碼",
            "captcha" to "請輸入左圖字元（非郵件）",
            "captchaRefresh" to "換一張圖",
            "captchaNote" to "圖片驗證碼（不是寄到信箱）。請看左圖字元輸入；「換一張圖」只換圖片。已註冊帳號登入也要填。",
            "login" to "登入網站帳號",
            "register" to "註冊寫入 MySQL",
            "notLoggedIn" to "尚未登入",
            "anonPrefix" to "匿名 ID：",
            "profileHeading" to "基本資料（與網站共用 MySQL，教學參考非診斷）",
            "nickname" to "暱稱",
            "birthYear" to "YYYY",
            "female" to "女",
            "male" to "男",
            "other" to "其他",
            "height" to "身高 (cm)",
            "weight" to "體重 (kg)",
            "conditions" to "特殊疾病（可複選）",
            "allergies" to "過敏（可複選，食療搜尋會避開）",
            "saveProfile" to "儲存基本資料到 MySQL",
            "symptoms" to "今日身體狀況",
            "discomfort" to "不舒服的地方",
            "cct2700" to "暖光 2700K",
            "cct4200" to "白光 4200K",
            "cct6500" to "冷光 6500K",
            "shotFace" to "拍臉／唇",
            "shotTongue" to "拍舌頭",
            "shotStool" to "拍大便",
            "shotUrine" to "拍尿尿",
            "alignHintFace" to "對準臉：髮際以下～下巴，兩耳以內",
            "alignHintTongue" to "對準舌：上緣對齊上排牙齒，舌體填滿黃框",
            "alignHintStool" to "對準大便：置於黃圓內；油光／淡脂為教學線索（非診斷）",
            "alignHintUrine" to "對準尿尿：置於黃圓內（教學示範，非診斷）",
            "alignReadyFace" to "臉部黃框已變窄、預覽放大兩倍，對準黃線後再按一次",
            "alignReadyTongue" to "舌頭預覽已放大兩倍，對準黃框後再按一次",
            "alignReadyStool" to "已切換後置鏡頭拍大便，對準後再按一次",
            "alignReadyUrine" to "已切換後置鏡頭拍尿尿，對準後再按一次",
            "alignReadyGeneric" to "已切換鏡頭，對準後再按一次",
            "circleNote" to "大便／尿尿：後置鏡頭＋黃圓；只寫文字判斷，不存照片。教學示範，非診斷。",
            "openPulse" to "寸關尺脈診（前置綠光補光，15 秒）",
            "save" to "送出今日紀錄",
            "bodyHeading" to "臟腑圖（有證型才放貼圖）",
            "bodyNote" to "依性別顯示身體圖；有證型的臟腑才放貼圖。教學示範，非診斷。",
            "organMapWeight" to "體重",
            "organMapTargetWeight" to "目標體重",
            "bodyAltBoy" to "男生五臟六腑圖",
            "bodyAltGirl" to "女生五臟六腑圖",
            "legendStrongHot" to "實證熱證",
            "legendStrongCold" to "實證寒證",
            "legendWeakHot" to "虛證熱證",
            "legendWeakCold" to "虛證寒證",
            "legendMoisture" to "濕氣較重",
            "organScoresHeading" to "臟腑平均分（僅有測到的來源）",
            "organ_heart" to "心",
            "organ_liver" to "肝",
            "organ_spleen" to "脾",
            "organ_stomach" to "胃",
            "organ_lung" to "肺",
            "organ_kidney" to "腎",
            "organ_gallbladder" to "膽",
            "organ_large_intestine" to "大腸",
            "organ_small_intestine" to "小腸",
            "organ_bladder" to "膀胱",
            "organ_uterus" to "子宮",
            "organ_mingmen" to "腎（命門）",
            "pulseOrganSummaryTitle" to "五臟六腑脈診簡結（教學參考，非診斷）",
            "pulseScoreToggle" to "脈搏分數",
            "pulseStepLeftCun" to "左寸",
            "pulseStepLeftGuan" to "左關",
            "pulseStepLeftChi" to "左尺",
            "pulseStepRightCun" to "右寸",
            "pulseStepRightGuan" to "右關",
            "pulseStepRightChi" to "右尺",
            "sessionSummaryHeading" to "今日檢測總結",
            "sessionSummaryIdle" to "送出紀錄後會顯示今日總結（教學示範，非診斷）。",
            "faceDetailToggle" to "臉色細部說明",
            "tongueDetailToggle" to "舌頭細部說明",
            "dayCumulativeDisclaimer" to "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。",
            "sourceFace" to "臉色",
            "sourceTongueBody" to "舌色",
            "sourceTongueCoat" to "舌苔",
            "sourceStool" to "大便",
            "sourceUrine" to "尿尿",
            "sourcePulse" to "脈搏",
            "dietLinkArticles" to "食譜文章搜尋（點開）",
            "dietLinkVideos" to "食譜影片搜尋（點開）",
            "affiliateCarouselLabel" to "健康導購推薦",
            "fitnessAffiliateCarouselLabel" to "健身／運動用品推薦",
            "mealNearbyAffiliateLabel" to "附近健康餐廳推薦",
            "mealRecipeDestAffiliateLabel" to "相關料理體驗／景點推薦",
            "acupointLinkImages" to "穴道按摩圖片搜尋（點開）",
            "acupointLinkVideos" to "穴道按摩影片搜尋（點開）",
            "dietLinkHint" to "下方可點連結搜尋（僅顯示文字標籤，不貼網址）",
            "trendHeading" to "臟腑分數趨勢",
            "trendNote" to "橫軸為檢測時間、縱軸為 1–10 分（近正常 10；8–10 健康）。每條線一種臟腑顏色，節點形狀也不同。與網站同一份 MySQL 紀錄。教學參考，非診斷。",
            "trendEmpty" to "尚無足夠紀錄可畫趨勢。",
            "trendChartTitle" to "分數趨勢",
            "trendAxisX" to "時間",
            "trendAxisY" to "分數",
            "mealNutrientTrendX" to "日期",
            "mealNutrientTrendY" to "相對建議量（%，0＝達標）",
            "nutrient_kcal" to "每日熱量",
            "nutrient_fiber" to "膳食纖維",
            "nutrient_calcium" to "鈣",
            "nutrient_iron" to "鐵",
            "nutrient_zinc" to "鋅",
            "nutrient_iodine" to "碘",
            "nutrient_selenium" to "硒",
            "nutrient_vitamin_b" to "維生素B",
            "nutrient_vitamin_c" to "維生素C",
            "nutrient_vitamin_d" to "維生素D",
            "nutrient_carb" to "碳水化合物",
            "nutrient_protein" to "蛋白質",
            "nutrient_fat" to "脂質",
            "nutrient_water" to "水分",
            "recipeHeading" to "今日食譜（教學示範）",
            "recipeNote" to "國家只列出過濾後仍有食譜的國家。日／韓／英文介面建檔時搜尋以中文進行，並保留您輸入的原文名稱。沒選「依身體狀況建議」時只排除過敏原；有選才依今日檢測濾除禁忌。",
            "recipeBodyAdvice" to "依身體狀況建議",
            "countryHint" to "輸入國家開頭",
            "recipeHint" to "選國家後開方格選單；未選可直接輸入名稱",
            "recipeEnsure" to "建立食譜",
            "recipeGridTitle" to "{country}的食譜",
            "recipeGridTitleGeneric" to "該國食譜",
            "recipeGridFilter" to "篩選食譜",
            "recipeGridClose" to "關閉",
            "recipeGridEmpty" to "沒有符合的食譜",
            "recipeListLoading" to "讀取食譜資料庫",
            "recipeGridMissingHint" to "沒有想要的食譜？在下方輸入名稱後建立。",
            "recipeGridCreateName" to "新食譜名稱",
            "recipePickCountryToCreate" to "請先選國家，再建立此食譜",
            "stepsHeading" to "今日步數（與飲食熱量對照，教學示範）",
            "stepsNote" to "依當日飲食熱量 ÷ 0.04 kcal/步 算出建議步數（約 3000–15000）；優先 Health Connect，否則計步感測器，也可手動。教學示範，非醫療／健身處方。",
            "stepsSummaryIdle" to "登入後可讀取／同步今日步數",
            "stepsSummary" to "攝取 {intake} kcal｜實際 {actual}／建議 {recommended} 步（差距 {gap}）｜消耗 {burned} kcal（Δ {delta}）｜來源 {source}",
            "stepsSummaryNoActual" to "攝取 {intake} kcal｜建議 {recommended} 步（尚未有實際步數）",
            "kcalRulerNeed" to "每日建議 {target} kcal",
            "kcalBarIntake" to "攝取 {n} kcal",
            "kcalBarBurn" to "消耗 {n} kcal",
            "kcalNetOver" to "淨攝取 {net} kcal，已超過每日建議 {target} kcal（超出 {over}）。",
            "kcalNetUnder" to "淨攝取 {net} kcal，低於每日建議 {target} kcal（尚餘 {under}）。",
            "kcalNetEqual" to "淨攝取 {net} kcal，約等於每日建議 {target} kcal。",
            "kcalNetNoTarget" to "淨攝取 {net} kcal（尚無年齡／性別建議熱量）。",
            "kcalNetEmpty" to "尚無當日飲食與運動熱量可對照。",
            "stepsRemainingNeed" to "還需約 {n} 步才達建議。",
            "stepsRemainingDone" to "已達建議步數（多出 {n} 步）。",
            "stepsRemainingExact" to "已剛好達建議步數。",
            "stepsRemainingUnknown" to "建議 {recommended} 步（尚未同步實際步數）。",
            "stepsManualHint" to "手動步數",
            "stepsRefresh" to "讀取／同步步數",
            "stepsSaveManual" to "儲存手動步數",
            "toastStepsSynced" to "步數已同步到 MySQL（網站可看）",
            "toastStepsNeedLogin" to "請先登入",
            "toastStepsManualEmpty" to "請輸入步數",
            "mealCalendarHeading" to "飲食日曆與營養對照",
            "mealCalendarNote" to "依基本資料年齡／性別對照衛福部建議量。選定上方食譜後可加入當日飲食；柱狀圖以達成率（%）比較攝取與建議量；趨勢圖為各日營養差（正＝超量、負＝不足）。教學示範，非營養處方。",
            "mealAdd" to "加入選定日飲食",
            "mealServingsHint" to "份量",
            "mealNutrientHeading" to "當日攝取 vs 建議量（達成率 %）",
            "mealTrendHeading" to "營養差額趨勢（中線＝建議量）",
            "mealIntakeSeries" to "攝取 %",
            "mealTargetSeries" to "建議 100%",
            "mealChartEmpty" to "尚無當日飲食紀錄可畫圖。",
            "mealEmptyDay" to "這天尚未記錄飲食。",
            "mealIdle" to "登入後可查看飲食日曆與營養對照",
            "mealTargetMeta" to "對照：{band}｜{gender}｜{date}",
            "mealCountLabel" to "{n} 餐",
            "mealKcalPct" to "熱量達成 {n}%",
            "mealRemove" to "刪除",
            "mealEdit" to "編輯",
            "mealSaveEdit" to "儲存變更",
            "mealCancelEdit" to "取消編輯",
            "mealMethodLink" to "做法搜尋",
            "mealMethodLinkFail" to "無法開啟做法搜尋",
            "mealPickRecipeFirst" to "請先選定上方食譜再加入。",
            "mealAdded" to "已加入飲食紀錄。",
            "mealUpdated" to "已更新飲食紀錄。",
            "mealDeleted" to "已刪除。",
            "mealBreakfast" to "早餐",
            "mealLunch" to "午餐",
            "mealDinner" to "晚餐",
            "mealSnack" to "點心",
            "mealCustom" to "餐點",
            "toastNeedCaptcha" to "請輸入左圖驗證碼（不是郵件）",
            "toastCaptchaFail" to "圖片驗證碼載入失敗：請用「套用」重試，並確認伺服器網址是 ipconfig 的真實 IPv4",
            "toastCaptchaDns" to "無法解析主機名稱（DNS）。請填 http://真實IPv4:8000（ipconfig 的 Wi‑Fi IPv4），不要用佔位或錯網段。",
            "toastCaptchaRefused" to "連線被拒（connection refused）。伺服器須 uvicorn --host 0.0.0.0:8000，且防火牆放行 TCP 8000。",
            "toastCaptchaTimeout" to "連線逾時。請確認與電腦同一 Wi‑Fi、IP 正確（現網常見為 192.168.66.x，不是 192.168.1.23），防火牆放行 8000，且 uvicorn 綁 0.0.0.0（勿 127.0.0.1）。",
            "toastCaptchaCleartext" to "系統阻擋明文 HTTP。App 已允許 cleartext；請確認網址是 http://（非 https）且為區網 IP。",
            "toastCaptchaDecode" to "伺服器有回應但驗證碼圖片解碼失敗。請再按「換一張圖」；若仍失敗請回報 logcat HealthingCaptcha。",
            "toastServerSaved" to "已套用伺服器網址，正在載入驗證碼",
            "toastServerEmpty" to "請先填入伺服器網址（格式 http://你的IPv4:8000，用 ipconfig 查）",
            "toastServerPlaceholder" to "192.168.x.x 只是範例佔位，請改成電腦的真實 IPv4（在 PC 執行 ipconfig 查看）。手機與電腦須同一 Wi-Fi，且 Windows 防火牆放行 TCP 8000。",
            "toastServerLoopback" to "手機不能填 127.0.0.1／localhost（那是手機自己）。請填電腦 Wi‑Fi 真實 IPv4，例如 http://192.168.66.30:8000，且 PC 上 uvicorn --host 0.0.0.0。",
            "toastServerUnreachable" to "無法連上伺服器（驗證碼才會空白）。請確認：ipconfig 真實 IPv4；同一 Wi‑Fi；uvicorn --host 0.0.0.0（勿只綁 127.0.0.1）；防火牆放行 TCP 8000。",
            "toastLoggedIn" to "已登入，資料來自 MySQL",
            "toastRegistered" to "已在 MySQL 建立帳號，請補齊基本資料後儲存",
            "toastSavedProfile" to "基本資料已寫入 MySQL",
            "toastSavedRecord" to "已寫入 MySQL，網站與 App 會看到同一份資料",
            "toastCircleSaved" to "已寫入 MySQL（文字判斷，未存照片）",
            "toastCircleBusy" to "分析中…",
            "circleAnalyzingStool" to "大便：分析中…",
            "circleAnalyzingUrine" to "尿尿：分析中…",
            "toastCircleTimeoutKeep" to "連線逾時／失敗：畫面上的大便／尿尿文字尚未更新（仍是舊判斷）",
            "toastFaceShot" to "已拍臉／唇",
            "toastTongueShot" to "已拍舌頭",
            "fallbackZh" to "（部分內容僅有中文，教學示範）",
            "localeSuggest" to "偵測到裝置語言為 {lang}，要切換嗎？（不會強制）",
            "localeSuggestSwitch" to "切換為 {lang}",
            "localeSuggestKeep" to "維持目前語言",
        ),
        "en" to mapOf(
            "appSub" to "Same MySQL as the website: accounts, readings, recipes stay in sync. Teaching demo, not a diagnosis.",
            "langLabel" to "Language",
            "serverHint" to "http://192.168.66.30:8000",
            "serverNote" to "On a phone enter the PC Wi‑Fi IPv4 from ipconfig (do not copy sample digits). Format http://YOUR-IPv4:8000. Not 192.168.x.x. Emulator: http://10.0.2.2:8000. Same Wi‑Fi; uvicorn --host 0.0.0.0; allow TCP 8000.",
            "serverApply" to "Apply",
            "password" to "Password",
            "captcha" to "Type characters from the image (not email)",
            "captchaRefresh" to "New image",
            "captchaNote" to "Image captcha (not sent to email). Type the characters in the picture; New image only refreshes it. Required for login and register.",
            "login" to "Log in",
            "register" to "Register to MySQL",
            "notLoggedIn" to "Not signed in",
            "anonPrefix" to "Anonymous ID: ",
            "profileHeading" to "Profile (shared MySQL; teaching reference, not diagnosis)",
            "nickname" to "Nickname",
            "birthYear" to "YYYY",
            "female" to "Female",
            "male" to "Male",
            "other" to "Other",
            "height" to "Height (cm)",
            "weight" to "Weight (kg)",
            "conditions" to "Conditions (multi-select)",
            "allergies" to "Allergies (multi-select; recipes avoid these)",
            "saveProfile" to "Save profile to MySQL",
            "symptoms" to "Today’s status",
            "discomfort" to "Where it hurts",
            "cct2700" to "Warm 2700K",
            "cct4200" to "Neutral 4200K",
            "cct6500" to "Cool 6500K",
            "shotFace" to "Face / lips",
            "shotTongue" to "Tongue",
            "shotStool" to "Stool",
            "shotUrine" to "Urine",
            "alignHintFace" to "Align face: hairline to chin, within both ears",
            "alignHintTongue" to "Align tongue: top edge with upper teeth; fill the yellow frame",
            "alignHintStool" to "Align stool: keep inside the yellow circle; sheen/pale fat are teaching cues (not diagnosis)",
            "alignHintUrine" to "Align urine: keep inside the yellow circle (teaching demo, not diagnosis)",
            "alignReadyFace" to "Face frame narrowed, preview 2× — align to the yellow lines, then press again",
            "alignReadyTongue" to "Tongue preview 2× — align to the yellow frame, then press again",
            "alignReadyStool" to "Switched to rear camera for stool — align, then press again",
            "alignReadyUrine" to "Switched to rear camera for urine — align, then press again",
            "alignReadyGeneric" to "Camera switched — align, then press again",
            "circleNote" to "Stool/urine: rear camera + yellow circle; text judgment only, no photo saved. Teaching demo.",
            "openPulse" to "Pulse (front camera + green fill, 15s)",
            "save" to "Submit today’s record",
            "bodyHeading" to "Organ map (stickers only with a pattern)",
            "bodyNote" to "Body map follows gender; stickers only for organs with a pattern. Teaching demo, not diagnosis.",
            "organMapWeight" to "Weight",
            "organMapTargetWeight" to "Target weight",
            "bodyAltBoy" to "Male organ diagram",
            "bodyAltGirl" to "Female organ diagram",
            "legendStrongHot" to "Excess heat",
            "legendStrongCold" to "Excess cold",
            "legendWeakHot" to "Deficiency heat",
            "legendWeakCold" to "Deficiency cold",
            "legendMoisture" to "Dampness",
            "organScoresHeading" to "Organ averages (measured sources only)",
            "organ_heart" to "Heart",
            "organ_liver" to "Liver",
            "organ_spleen" to "Spleen",
            "organ_stomach" to "Stomach",
            "organ_lung" to "Lung",
            "organ_kidney" to "Kidney",
            "organ_gallbladder" to "Gallbladder",
            "organ_large_intestine" to "Large intestine",
            "organ_small_intestine" to "Small intestine",
            "organ_bladder" to "Bladder",
            "organ_uterus" to "Uterus",
            "organ_mingmen" to "Kidney (Mingmen)",
            "pulseOrganSummaryTitle" to "Zang-fu pulse notes (teaching demo, not diagnosis)",
            "pulseScoreToggle" to "Pulse scores",
            "pulseStepLeftCun" to "L-cun",
            "pulseStepLeftGuan" to "L-guan",
            "pulseStepLeftChi" to "L-chi",
            "pulseStepRightCun" to "R-cun",
            "pulseStepRightGuan" to "R-guan",
            "pulseStepRightChi" to "R-chi",
            "sessionSummaryHeading" to "Today’s session summary",
            "sessionSummaryIdle" to "Submit today’s record to see the session summary (teaching demo, not diagnosis).",
            "faceDetailToggle" to "Face detail",
            "tongueDetailToggle" to "Tongue detail",
            "dayCumulativeDisclaimer" to "Below is today’s cumulative session (retakes on the same day update only that item). Teaching demo, not a diagnosis.",
            "sourceFace" to "Face",
            "sourceTongueBody" to "Tongue body",
            "sourceTongueCoat" to "Tongue coat",
            "sourceStool" to "Stool",
            "sourceUrine" to "Urine",
            "sourcePulse" to "Pulse",
            "dietLinkArticles" to "Recipe article search (tap)",
            "dietLinkVideos" to "Recipe video search (tap)",
            "affiliateCarouselLabel" to "Healthy picks",
            "fitnessAffiliateCarouselLabel" to "Fitness & gym gear",
            "mealNearbyAffiliateLabel" to "Nearby healthy restaurants",
            "mealRecipeDestAffiliateLabel" to "Related cooking trips & destinations",
            "acupointLinkImages" to "Acupoint massage image search (tap)",
            "acupointLinkVideos" to "Acupoint massage video search (tap)",
            "dietLinkHint" to "Use the labeled links below (no raw URLs shown)",
            "trendHeading" to "Organ score trend",
            "trendNote" to "X = reading time, Y = 1–10 (near baseline → 10; 8–10 healthy). One color/marker per organ. Same MySQL records as the website. Teaching reference, not diagnosis.",
            "trendEmpty" to "Not enough history to draw a trend yet.",
            "trendChartTitle" to "Score trend",
            "trendAxisX" to "Time",
            "trendAxisY" to "Score",
            "mealNutrientTrendX" to "Day",
            "mealNutrientTrendY" to "% vs target (0 = on target)",
            "nutrient_kcal" to "Calories",
            "nutrient_fiber" to "Fiber",
            "nutrient_calcium" to "Calcium",
            "nutrient_iron" to "Iron",
            "nutrient_zinc" to "Zinc",
            "nutrient_iodine" to "Iodine",
            "nutrient_selenium" to "Selenium",
            "nutrient_vitamin_b" to "Vitamin B",
            "nutrient_vitamin_c" to "Vitamin C",
            "nutrient_vitamin_d" to "Vitamin D",
            "nutrient_carb" to "Carbs",
            "nutrient_protein" to "Protein",
            "nutrient_fat" to "Fat",
            "nutrient_water" to "Water",
            "recipeHeading" to "Today’s recipes (teaching demo)",
            "recipeNote" to "Countries listed still have a usable recipe. Research runs in Chinese for EN/JA/KO UI while your typed name is kept. With body advice off, only allergens are excluded; with it on, today’s reading also filters contraindications.",
            "recipeBodyAdvice" to "Suggest by body reading",
            "countryHint" to "Type a country prefix",
            "recipeHint" to "Pick a country for the recipe grid, or type a dish name",
            "recipeEnsure" to "Create recipe",
            "recipeGridTitle" to "Recipes for {country}",
            "recipeGridTitleGeneric" to "Country recipes",
            "recipeGridFilter" to "Filter recipes",
            "recipeGridClose" to "Close",
            "recipeGridEmpty" to "No matching recipes",
            "recipeListLoading" to "Reading recipe database…",
            "recipeGridMissingHint" to "Missing a dish? Type a name below and create it.",
            "recipeGridCreateName" to "New recipe name",
            "recipePickCountryToCreate" to "Pick a country first, then create this recipe",
            "stepsHeading" to "Today’s steps (vs meal calories; teaching demo)",
            "stepsNote" to "Recommended steps = meal kcal ÷ 0.04 kcal/step (clamped ~3000–15000). Prefers Health Connect, then step sensor, or manual. Teaching demo, not medical/fitness advice.",
            "stepsSummaryIdle" to "Sign in to read/sync today’s steps",
            "stepsSummary" to "Intake {intake} kcal · actual {actual} / recommended {recommended} (gap {gap}) · burned {burned} kcal (Δ {delta}) · {source}",
            "stepsSummaryNoActual" to "Intake {intake} kcal · recommended {recommended} (no actual steps yet)",
            "kcalRulerNeed" to "Daily need {target} kcal",
            "kcalBarIntake" to "Intake {n} kcal",
            "kcalBarBurn" to "Burn {n} kcal",
            "kcalNetOver" to "Net intake {net} kcal exceeds daily need {target} kcal (over by {over}).",
            "kcalNetUnder" to "Net intake {net} kcal is under daily need {target} kcal ({under} left).",
            "kcalNetEqual" to "Net intake {net} kcal matches daily need {target} kcal.",
            "kcalNetNoTarget" to "Net intake {net} kcal (no age/gender calorie target yet).",
            "kcalNetEmpty" to "No meal or exercise calories to compare yet.",
            "stepsRemainingNeed" to "About {n} more steps to reach the suggestion.",
            "stepsRemainingDone" to "Step suggestion met ({n} extra).",
            "stepsRemainingExact" to "Step suggestion met exactly.",
            "stepsRemainingUnknown" to "Suggested {recommended} steps (actual steps not synced yet).",
            "stepsManualHint" to "Manual steps",
            "stepsRefresh" to "Read / sync steps",
            "stepsSaveManual" to "Save manual steps",
            "toastStepsSynced" to "Steps synced to MySQL (visible on website)",
            "toastStepsNeedLogin" to "Sign in first",
            "toastStepsManualEmpty" to "Enter a step count",
            "mealCalendarHeading" to "Meal calendar & nutrients",
            "mealCalendarNote" to "Compares daily intake with age/gender targets. Pick a recipe above, add breakfast/lunch/dinner/snack; bar chart = % of target; trend = daily nutrient gaps (+ over / − under). Teaching demo only.",
            "mealAdd" to "Add to selected day",
            "mealServingsHint" to "Servings",
            "mealNutrientHeading" to "Intake vs target (% of recommended)",
            "mealTrendHeading" to "Nutrient surplus trend (center = daily target)",
            "mealIntakeSeries" to "Intake %",
            "mealTargetSeries" to "Target 100%",
            "mealChartEmpty" to "No meals yet to chart for this day.",
            "mealEmptyDay" to "No meals logged for this day.",
            "mealIdle" to "Sign in to view the meal calendar and nutrient comparison",
            "mealTargetMeta" to "Targets: {band} · {gender} · {date}",
            "mealCountLabel" to "{n} meals",
            "mealKcalPct" to "Calories {n}% of target",
            "mealRemove" to "Remove",
            "mealEdit" to "Edit",
            "mealSaveEdit" to "Save changes",
            "mealCancelEdit" to "Cancel edit",
            "mealMethodLink" to "How-to search",
            "mealMethodLinkFail" to "Could not open how-to search",
            "mealPickRecipeFirst" to "Select a recipe above first.",
            "mealAdded" to "Meal added.",
            "mealUpdated" to "Meal updated.",
            "mealDeleted" to "Removed.",
            "mealBreakfast" to "Breakfast",
            "mealLunch" to "Lunch",
            "mealDinner" to "Dinner",
            "mealSnack" to "Snack",
            "mealCustom" to "Meal",
            "toastNeedCaptcha" to "Enter the image captcha (not email)",
            "toastCaptchaFail" to "Captcha image failed — tap Apply and use the real IPv4 from ipconfig",
            "toastCaptchaDns" to "DNS: cannot resolve host. Use http://REAL-IPv4:8000 from ipconfig Wi‑Fi IPv4 — not a placeholder or wrong subnet.",
            "toastCaptchaRefused" to "Connection refused. Run uvicorn --host 0.0.0.0:8000 and allow TCP 8000 in the firewall.",
            "toastCaptchaTimeout" to "Timed out. Same Wi‑Fi, correct IP (often 192.168.66.x here, not 192.168.1.23), firewall TCP 8000, uvicorn on 0.0.0.0 (not 127.0.0.1).",
            "toastCaptchaCleartext" to "Cleartext HTTP blocked. App allows cleartext; use http:// (not https) and a LAN IP.",
            "toastCaptchaDecode" to "Server responded but captcha image decode failed. Tap New image; if it persists, report logcat HealthingCaptcha.",
            "toastServerSaved" to "Server URL applied; loading captcha",
            "toastServerEmpty" to "Enter server URL (http://YOUR-IPv4:8000 from ipconfig)",
            "toastServerPlaceholder" to "192.168.x.x is only a placeholder. Use the PC real IPv4 (run ipconfig). Phone and PC must share Wi-Fi; allow TCP 8000 in Windows Firewall.",
            "toastServerLoopback" to "Do not use 127.0.0.1/localhost on a phone (that is the phone itself). Use the PC Wi‑Fi IPv4, e.g. http://192.168.66.30:8000, with uvicorn --host 0.0.0.0.",
            "toastServerUnreachable" to "Cannot reach server (blank captcha). Check: real IPv4 from ipconfig; same Wi‑Fi; uvicorn --host 0.0.0.0 (not 127.0.0.1 only); Firewall TCP 8000.",
            "toastLoggedIn" to "Signed in — data from MySQL",
            "toastRegistered" to "Account created in MySQL; complete profile and save",
            "toastSavedProfile" to "Profile saved to MySQL",
            "toastSavedRecord" to "Saved to MySQL; website and app share the same data",
            "toastCircleSaved" to "Saved to MySQL (text judgment, no photo stored)",
            "toastCircleBusy" to "Analyzing…",
            "circleAnalyzingStool" to "Stool: analyzing…",
            "circleAnalyzingUrine" to "Urine: analyzing…",
            "toastCircleTimeoutKeep" to "Timeout/error: on-screen stool/urine text was NOT updated (old judgment kept)",
            "toastFaceShot" to "Face/lips captured",
            "toastTongueShot" to "Tongue captured",
            "fallbackZh" to "(Some content is Chinese-only; teaching demo)",
            "localeSuggest" to "Device language looks like {lang}. Switch? (optional)",
            "localeSuggestSwitch" to "Switch to {lang}",
            "localeSuggestKeep" to "Keep current language",
        ),
        "ja" to mapOf(
            "appSub" to "サイトと同じ MySQL：アカウント・検査・レシピを同期。教材デモであり診断ではありません。",
            "langLabel" to "言語",
            "serverHint" to "http://192.168.66.30:8000",
            "serverNote" to "実機は PC の Wi‑Fi 実 IPv4（ipconfig、例の数字をコピーしない）。形式 http://実IPv4:8000。192.168.x.x 不可。エミュレータは http://10.0.2.2:8000。同一 Wi‑Fi、uvicorn --host 0.0.0.0、TCP 8000 許可。",
            "serverApply" to "適用",
            "password" to "パスワード",
            "captcha" to "左の画像の文字を入力（メールではありません）",
            "captchaRefresh" to "画像を更新",
            "captchaNote" to "画像認証です（メール送信ではありません）。左の文字を入力。「画像を更新」は画像の切替のみ。ログイン／登録とも必要です。",
            "login" to "ログイン",
            "register" to "MySQL に登録",
            "notLoggedIn" to "未ログイン",
            "anonPrefix" to "匿名 ID：",
            "profileHeading" to "基本情報（共有 MySQL・教材参考・非診断）",
            "nickname" to "ニックネーム",
            "birthYear" to "YYYY",
            "female" to "女",
            "male" to "男",
            "other" to "その他",
            "height" to "身長 (cm)",
            "weight" to "体重 (kg)",
            "conditions" to "持病（複数可）",
            "allergies" to "アレルギー（複数可・レシピは回避）",
            "saveProfile" to "基本情報を MySQL に保存",
            "symptoms" to "今日の体調",
            "discomfort" to "つらい箇所",
            "cct2700" to "暖色 2700K",
            "cct4200" to "白色 4200K",
            "cct6500" to "寒色 6500K",
            "shotFace" to "顔／唇",
            "shotTongue" to "舌",
            "shotStool" to "便",
            "shotUrine" to "尿",
            "alignHintFace" to "顔合わせ：生え際〜あご、両耳の内側",
            "alignHintTongue" to "舌合わせ：上縁を上の歯に揃え、黄枠を埋める",
            "alignHintStool" to "便合わせ：黄円の中へ。油光／淡い脂は教材の手がかり（診断ではない）",
            "alignHintUrine" to "尿合わせ：黄円の中へ（教材デモ、診断ではない）",
            "alignReadyFace" to "顔の黄枠を狭め、プレビュー2倍。黄線に合わせてもう一度",
            "alignReadyTongue" to "舌プレビュー2倍。黄枠に合わせてもう一度",
            "alignReadyStool" to "便撮影用にリアカメラへ切替。合わせてもう一度",
            "alignReadyUrine" to "尿撮影用にリアカメラへ切替。合わせてもう一度",
            "alignReadyGeneric" to "カメラ切替済み。合わせてもう一度",
            "circleNote" to "便／尿：リアカメラ＋黄円。文字判定のみ、写真は保存しません。教材デモ。",
            "openPulse" to "寸関尺脈診（前面緑補光・15秒）",
            "save" to "今日の記録を送る",
            "bodyHeading" to "臓腑図（証型があるときだけステッカー）",
            "bodyNote" to "性別に応じた体図。証型がある臓腑だけステッカー。教材デモであり診断ではありません。",
            "organMapWeight" to "体重",
            "organMapTargetWeight" to "目標体重",
            "bodyAltBoy" to "男性の五臓六腑図",
            "bodyAltGirl" to "女性の五臓六腑図",
            "legendStrongHot" to "実証熱証",
            "legendStrongCold" to "実証寒証",
            "legendWeakHot" to "虚証熱証",
            "legendWeakCold" to "虚証寒証",
            "legendMoisture" to "湿が強い",
            "organScoresHeading" to "臓腑平均点（測定した源のみ）",
            "organ_heart" to "心",
            "organ_liver" to "肝",
            "organ_spleen" to "脾",
            "organ_stomach" to "胃",
            "organ_lung" to "肺",
            "organ_kidney" to "腎",
            "organ_gallbladder" to "胆",
            "organ_large_intestine" to "大腸",
            "organ_small_intestine" to "小腸",
            "organ_bladder" to "膀胱",
            "organ_uterus" to "子宮",
            "organ_mingmen" to "腎（命門）",
            "pulseOrganSummaryTitle" to "五臓六腑脈診要約（教材デモ・診断ではありません）",
            "pulseScoreToggle" to "脈拍スコア",
            "pulseStepLeftCun" to "左寸",
            "pulseStepLeftGuan" to "左関",
            "pulseStepLeftChi" to "左尺",
            "pulseStepRightCun" to "右寸",
            "pulseStepRightGuan" to "右関",
            "pulseStepRightChi" to "右尺",
            "sessionSummaryHeading" to "本日の検査まとめ",
            "sessionSummaryIdle" to "記録を送ると本日のまとめが表示されます（教材デモ、診断ではありません）。",
            "faceDetailToggle" to "顔色の細部説明",
            "tongueDetailToggle" to "舌の細部説明",
            "dayCumulativeDisclaimer" to "以下は本日の累積検査です（同日内の撮り直しはその項目のみ更新）。教材デモであり診断ではありません。",
            "sourceFace" to "顔色",
            "sourceTongueBody" to "舌色",
            "sourceTongueCoat" to "舌苔",
            "sourceStool" to "便",
            "sourceUrine" to "尿",
            "sourcePulse" to "脈",
            "dietLinkArticles" to "レシピ記事検索（タップ）",
            "dietLinkVideos" to "レシピ動画検索（タップ）",
            "affiliateCarouselLabel" to "ヘルシー導購",
            "fitnessAffiliateCarouselLabel" to "フィットネス／ジム用品",
            "mealNearbyAffiliateLabel" to "近くのヘルシーレストラン",
            "mealRecipeDestAffiliateLabel" to "関連の料理体験・スポット",
            "acupointLinkImages" to "経穴マッサージ画像（タップ）",
            "acupointLinkVideos" to "経穴マッサージ動画（タップ）",
            "dietLinkHint" to "下のラベル付きリンクをタップ（URL は表示しません）",
            "trendHeading" to "臓腑スコア推移",
            "trendNote" to "横軸＝検出時刻、縦軸＝1–10（基準色に近いほど10；8–10 健康）。臓腑ごとに色と点形。サイトと同じ MySQL。教材参考であり診断ではありません。",
            "trendEmpty" to "推移を描く記録がまだありません。",
            "trendChartTitle" to "スコア推移",
            "trendAxisX" to "時刻",
            "trendAxisY" to "スコア",
            "mealNutrientTrendX" to "日",
            "mealNutrientTrendY" to "目安比（%、0＝達成）",
            "nutrient_kcal" to "カロリー",
            "nutrient_fiber" to "食物繊維",
            "nutrient_calcium" to "カルシウム",
            "nutrient_iron" to "鉄",
            "nutrient_zinc" to "亜鉛",
            "nutrient_iodine" to "ヨウ素",
            "nutrient_selenium" to "セレン",
            "nutrient_vitamin_b" to "ビタミンB",
            "nutrient_vitamin_c" to "ビタミンC",
            "nutrient_vitamin_d" to "ビタミンD",
            "nutrient_carb" to "炭水化物",
            "nutrient_protein" to "たんぱく質",
            "nutrient_fat" to "脂質",
            "nutrient_water" to "水分",
            "recipeHeading" to "本日のレシピ（教材デモ）",
            "recipeNote" to "表示する国は絞り込み後にレシピが残る国だけ。日／英／韓国語UIでは検索は中国語で行い、入力した原名は保持します。「体調に合わせて提案」オフ時はアレルゲンのみ除外。",
            "recipeBodyAdvice" to "体調に合わせて提案",
            "countryHint" to "国名の先頭を入力",
            "recipeHint" to "国を選ぶと格子一覧。未選択なら料理名を入力",
            "recipeEnsure" to "レシピを作成",
            "recipeGridTitle" to "{country}のレシピ",
            "recipeGridTitleGeneric" to "この国のレシピ",
            "recipeGridFilter" to "レシピを絞り込み",
            "recipeGridClose" to "閉じる",
            "recipeGridEmpty" to "一致するレシピがありません",
            "recipeListLoading" to "レシピデータベース読み取り中",
            "recipeGridMissingHint" to "ない料理は下に名前を入れて作成できます。",
            "recipeGridCreateName" to "新しいレシピ名",
            "recipePickCountryToCreate" to "先に国を選んでからレシピを作成してください",
            "stepsHeading" to "本日の歩数（食事カロリー対照・教材デモ）",
            "stepsNote" to "食事カロリー ÷ 0.04 kcal/歩（目安 3000–15000）。Health Connect 優先、なければセンサー、手入力可。教材デモであり医療／運動処方ではありません。",
            "stepsSummaryIdle" to "ログイン後に本日の歩数を読取／同期できます",
            "stepsSummary" to "摂取 {intake} kcal｜実際 {actual}／目安 {recommended} 歩（差 {gap}）｜消費 {burned} kcal（Δ {delta}）｜{source}",
            "stepsSummaryNoActual" to "摂取 {intake} kcal｜目安 {recommended} 歩（実際なし）",
            "kcalRulerNeed" to "1日の目安 {target} kcal",
            "kcalBarIntake" to "摂取 {n} kcal",
            "kcalBarBurn" to "消費 {n} kcal",
            "kcalNetOver" to "純摂取 {net} kcal が1日の目安 {target} kcal を超えています（超過 {over}）。",
            "kcalNetUnder" to "純摂取 {net} kcal は1日の目安 {target} kcal 未満です（残り {under}）。",
            "kcalNetEqual" to "純摂取 {net} kcal は1日の目安 {target} kcal とほぼ同じです。",
            "kcalNetNoTarget" to "純摂取 {net} kcal（年齢・性別の目安熱量なし）。",
            "kcalNetEmpty" to "当日の食事・運動カロリーがまだありません。",
            "stepsRemainingNeed" to "目安まであと約 {n} 歩。",
            "stepsRemainingDone" to "目安歩数に到達（+{n} 歩）。",
            "stepsRemainingExact" to "目安歩数にちょうど到達。",
            "stepsRemainingUnknown" to "目安 {recommended} 歩（実際の歩数は未同期）。",
            "stepsManualHint" to "手入力の歩数",
            "stepsRefresh" to "歩数を読取／同期",
            "stepsSaveManual" to "手入力を保存",
            "toastStepsSynced" to "歩数を MySQL に同期（サイトで表示可）",
            "toastStepsNeedLogin" to "先にログインしてください",
            "toastStepsManualEmpty" to "歩数を入力してください",
            "mealCalendarHeading" to "食事カレンダーと栄養",
            "mealCalendarNote" to "年齢・性別の目安と比較。上のレシピを選んで当日に追加。棒グラフは達成率（%）、トレンドは栄養差額（正＝超過・負＝不足）。教材デモです。",
            "mealAdd" to "選択日の食事に追加",
            "mealServingsHint" to "分量",
            "mealNutrientHeading" to "当日の摂取 vs 目安（達成率 %）",
            "mealTrendHeading" to "栄養差額トレンド（中央線＝目安）",
            "mealIntakeSeries" to "摂取 %",
            "mealTargetSeries" to "目安 100%",
            "mealChartEmpty" to "この日の食事記録がなくグラフを描けません。",
            "mealEmptyDay" to "この日の食事記録はありません。",
            "mealIdle" to "ログイン後に食事カレンダーと栄養対照を表示できます",
            "mealTargetMeta" to "対照：{band}｜{gender}｜{date}",
            "mealCountLabel" to "{n} 食",
            "mealKcalPct" to "熱量達成 {n}%",
            "mealRemove" to "削除",
            "mealEdit" to "編集",
            "mealSaveEdit" to "変更を保存",
            "mealCancelEdit" to "編集を取消",
            "mealMethodLink" to "作り方検索",
            "mealMethodLinkFail" to "作り方検索を開けません",
            "mealPickRecipeFirst" to "先に上のレシピを選んでください。",
            "mealAdded" to "食事を追加しました。",
            "mealUpdated" to "食事を更新しました。",
            "mealDeleted" to "削除しました。",
            "mealBreakfast" to "朝食",
            "mealLunch" to "昼食",
            "mealDinner" to "夕食",
            "mealSnack" to "間食",
            "mealCustom" to "食事",
            "toastNeedCaptcha" to "左の画像の文字を入力（メールではありません）",
            "toastCaptchaFail" to "認証画像の読込失敗。適用を押し、ipconfig の実 IPv4 を確認",
            "toastCaptchaDns" to "DNS：ホスト解決失敗。http://実IPv4:8000（ipconfig の Wi‑Fi）を入力。",
            "toastCaptchaRefused" to "接続拒否。uvicorn --host 0.0.0.0:8000 と TCP 8000 許可が必要。",
            "toastCaptchaTimeout" to "タイムアウト。同一 Wi‑Fi・正しい IP（ここでは 192.168.66.x が多く、192.168.1.23 ではない）・TCP 8000・uvicorn は 0.0.0.0（127.0.0.1 のみ不可）。",
            "toastCaptchaCleartext" to "平文 HTTP が拒否。App は cleartext 許可済み。http://（https 不可）と LAN IP を使用。",
            "toastCaptchaDecode" to "応答はあるが画像デコード失敗。「画像を更新」を再試行。継続時は logcat HealthingCaptcha。",
            "toastServerSaved" to "サーバーURLを適用。認証画像を読み込み中",
            "toastServerEmpty" to "サーバーURLを入力（http://実IPv4:8000、ipconfig）",
            "toastServerPlaceholder" to "192.168.x.x は例です。PC の実 IPv4 を入力（ipconfig）。同一 Wi-Fi、ファイアウォールで TCP 8000 を許可。",
            "toastServerLoopback" to "実機では 127.0.0.1／localhost は使えません（端末自身）。PC の Wi‑Fi 実 IPv4（例 http://192.168.66.30:8000）と uvicorn --host 0.0.0.0 を使用。",
            "toastServerUnreachable" to "接続失敗（画像が空白）。実 IPv4／同一 Wi‑Fi／uvicorn --host 0.0.0.0（127.0.0.1 のみ不可）／TCP 8000 を確認。",
            "toastLoggedIn" to "ログインしました（MySQL）",
            "toastRegistered" to "MySQL にアカウントを作成しました。基本情報を保存してください",
            "toastSavedProfile" to "基本情報を MySQL に保存しました",
            "toastSavedRecord" to "MySQL に保存。サイトと App で同じデータです",
            "toastCircleSaved" to "MySQL に保存（文字判定・写真なし）",
            "toastCircleBusy" to "分析中…",
            "circleAnalyzingStool" to "大便：分析中…",
            "circleAnalyzingUrine" to "尿尿：分析中…",
            "toastCircleTimeoutKeep" to "タイムアウト／失敗：画面の便／尿の文字は更新されていません（旧判定のまま）",
            "toastFaceShot" to "顔／唇を撮影しました",
            "toastTongueShot" to "舌を撮影しました",
            "fallbackZh" to "（一部は中国語のみ・教材デモ）",
            "localeSuggest" to "端末の言語が {lang} のようです。切り替えますか？（任意）",
            "localeSuggestSwitch" to "{lang} に切り替える",
            "localeSuggestKeep" to "今の言語のまま",
        ),
        "ko" to mapOf(
            "appSub" to "웹과 같은 MySQL: 계정·검사·레시피 동기화. 교육 시연이며 진단이 아닙니다.",
            "langLabel" to "언어",
            "serverHint" to "http://192.168.66.30:8000",
            "serverNote" to "실기는 PC Wi‑Fi 실제 IPv4(ipconfig, 예시 숫자 복사 금지). 형식 http://실제IPv4:8000. 192.168.x.x 금지. 에뮬레이터: http://10.0.2.2:8000. 같은 Wi‑Fi, uvicorn --host 0.0.0.0, TCP 8000 허용.",
            "serverApply" to "적용",
            "password" to "비밀번호",
            "captcha" to "왼쪽 그림 글자 입력(이메일이 아님)",
            "captchaRefresh" to "그림 바꾸기",
            "captchaNote" to "그림 인증입니다(이메일 발송 아님). 왼쪽 글자를 입력하세요. 「그림 바꾸기」는 이미지만 갱신합니다. 로그인/등록 모두 필요합니다.",
            "login" to "로그인",
            "register" to "MySQL에 등록",
            "notLoggedIn" to "로그인 안 됨",
            "anonPrefix" to "익명 ID: ",
            "profileHeading" to "기본 정보(공유 MySQL · 교육 참고 · 비진단)",
            "nickname" to "닉네임",
            "birthYear" to "YYYY",
            "female" to "여",
            "male" to "남",
            "other" to "기타",
            "height" to "키 (cm)",
            "weight" to "체중 (kg)",
            "conditions" to "특수 질환(복수 선택)",
            "allergies" to "알레르기(복수 선택, 레시피에서 피함)",
            "saveProfile" to "기본 정보를 MySQL에 저장",
            "symptoms" to "오늘 몸 상태",
            "discomfort" to "불편한 곳",
            "cct2700" to "따뜻한 빛 2700K",
            "cct4200" to "흰 빛 4200K",
            "cct6500" to "차가운 빛 6500K",
            "shotFace" to "얼굴/입술",
            "shotTongue" to "혀",
            "shotStool" to "대변",
            "shotUrine" to "소변",
            "alignHintFace" to "얼굴 맞춤: 헤어라인~턱, 양 귀 안쪽",
            "alignHintTongue" to "혀 맞춤: 상단을 윗니에 맞추고 노란 칸을 채우세요",
            "alignHintStool" to "대변 맞춤: 노란 원 안에 두세요. 유광/옅은 지방은 교육용 단서(진단 아님)",
            "alignHintUrine" to "소변 맞춤: 노란 원 안에 두세요(교육 시연, 진단 아님)",
            "alignReadyFace" to "얼굴 노란 칸이 좁아지고 미리보기 2배 — 노란 선에 맞춘 뒤 다시 누르세요",
            "alignReadyTongue" to "혀 미리보기 2배 — 노란 칸에 맞춘 뒤 다시 누르세요",
            "alignReadyStool" to "대변 촬영용 후면 카메라로 전환 — 맞춘 뒤 다시 누르세요",
            "alignReadyUrine" to "소변 촬영용 후면 카메라로 전환 — 맞춘 뒤 다시 누르세요",
            "alignReadyGeneric" to "카메라 전환됨 — 맞춘 뒤 다시 누르세요",
            "circleNote" to "대변/소변: 후면 카메라+노란 원. 글자 판단만, 사진 미저장. 교육 시연.",
            "openPulse" to "촌관척 맥진(전면 녹광 보광, 15초)",
            "save" to "오늘 기록 보내기",
            "bodyHeading" to "장부도(증형이 있을 때만 스티커)",
            "bodyNote" to "성별에 따른 체형도. 증형이 있는 장부만 스티커. 교육 시연이며 진단이 아닙니다.",
            "organMapWeight" to "체중",
            "organMapTargetWeight" to "목표 체중",
            "bodyAltBoy" to "남성 오장육부도",
            "bodyAltGirl" to "여성 오장육부도",
            "legendStrongHot" to "실증 열증",
            "legendStrongCold" to "실증 한증",
            "legendWeakHot" to "허증 열증",
            "legendWeakCold" to "허증 한증",
            "legendMoisture" to "습이 무거움",
            "organScoresHeading" to "장부 평균 점수(측정된 출처만)",
            "organ_heart" to "심",
            "organ_liver" to "간",
            "organ_spleen" to "비",
            "organ_stomach" to "위",
            "organ_lung" to "폐",
            "organ_kidney" to "신",
            "organ_gallbladder" to "담",
            "organ_large_intestine" to "대장",
            "organ_small_intestine" to "소장",
            "organ_bladder" to "방광",
            "organ_uterus" to "자궁",
            "organ_mingmen" to "신(명문)",
            "pulseOrganSummaryTitle" to "오장육부 맥진 요약(교육 시연, 진단 아님)",
            "pulseScoreToggle" to "맥박 점수",
            "pulseStepLeftCun" to "좌촌",
            "pulseStepLeftGuan" to "좌관",
            "pulseStepLeftChi" to "좌척",
            "pulseStepRightCun" to "우촌",
            "pulseStepRightGuan" to "우관",
            "pulseStepRightChi" to "우척",
            "sessionSummaryHeading" to "오늘 검사 요약",
            "sessionSummaryIdle" to "기록을 보내면 오늘 요약이 표시됩니다(교육 시연, 진단 아님).",
            "faceDetailToggle" to "안색 세부 설명",
            "tongueDetailToggle" to "혀 세부 설명",
            "dayCumulativeDisclaimer" to "아래는 오늘 누적 검사입니다(같은 날 재촬영은 해당 항목만 갱신). 교육 시연이며 진단이 아닙니다.",
            "sourceFace" to "얼굴색",
            "sourceTongueBody" to "혀색",
            "sourceTongueCoat" to "설태",
            "sourceStool" to "대변",
            "sourceUrine" to "소변",
            "sourcePulse" to "맥박",
            "dietLinkArticles" to "레시피 글 검색(탭)",
            "dietLinkVideos" to "레시피 영상 검색(탭)",
            "affiliateCarouselLabel" to "건강 추천 쇼핑",
            "fitnessAffiliateCarouselLabel" to "피트니스／운동 용품",
            "mealNearbyAffiliateLabel" to "근처 건강 레스토랑",
            "mealRecipeDestAffiliateLabel" to "관련 요리 체험／여행지",
            "acupointLinkImages" to "혈자리 마사지 이미지(탭)",
            "acupointLinkVideos" to "혈자리 마사지 영상(탭)",
            "dietLinkHint" to "아래 라벨 링크를 탭하세요(URL은 표시하지 않음)",
            "trendHeading" to "장부 점수 추세",
            "trendNote" to "가로=검사 시각, 세로=1–10(기본색에 가까울수록 10; 8–10 건강). 장부마다 색·점 모양. 웹과 같은 MySQL. 교육 참고이며 진단이 아닙니다.",
            "trendEmpty" to "추세를 그릴 기록이 아직 없습니다.",
            "trendChartTitle" to "점수 추세",
            "trendAxisX" to "시간",
            "trendAxisY" to "점수",
            "mealNutrientTrendX" to "일",
            "mealNutrientTrendY" to "권장 대비 %(0=달성)",
            "nutrient_kcal" to "열량",
            "nutrient_fiber" to "식이섬유",
            "nutrient_calcium" to "칼슘",
            "nutrient_iron" to "철",
            "nutrient_zinc" to "아연",
            "nutrient_iodine" to "요오드",
            "nutrient_selenium" to "셀레늄",
            "nutrient_vitamin_b" to "비타민 B",
            "nutrient_vitamin_c" to "비타민 C",
            "nutrient_vitamin_d" to "비타민 D",
            "nutrient_carb" to "탄수화물",
            "nutrient_protein" to "단백질",
            "nutrient_fat" to "지방",
            "nutrient_water" to "수분",
            "recipeHeading" to "오늘의 레시피(교육 시연)",
            "recipeNote" to "나라는 걸러낸 뒤 레시피가 남은 곳만. 한/영/일 UI에서는 중국어로 검색하며 입력한 원문 이름은 유지합니다. 몸 상태 추천을 끄면 알레르기만 제외.",
            "recipeBodyAdvice" to "몸 상태에 맞춰 추천",
            "countryHint" to "국가 앞글자 입력",
            "recipeHint" to "국가 선택 후 격자 목록, 미선택 시 요리명 입력",
            "recipeEnsure" to "레시피 만들기",
            "recipeGridTitle" to "{country} 레시피",
            "recipeGridTitleGeneric" to "이 국가 레시피",
            "recipeGridFilter" to "레시피 필터",
            "recipeGridClose" to "닫기",
            "recipeGridEmpty" to "일치하는 레시피 없음",
            "recipeListLoading" to "레시피 데이터베이스 읽는 중",
            "recipeGridMissingHint" to "원하는 요리가 없으면 아래에 이름을 넣고 만드세요.",
            "recipeGridCreateName" to "새 레시피 이름",
            "recipePickCountryToCreate" to "먼저 국가를 선택한 뒤 레시피를 만드세요",
            "stepsHeading" to "오늘 걸음 수(식사 열량 대조 · 교육 시연)",
            "stepsNote" to "식사 열량 ÷ 0.04 kcal/걸음(약 3000–15000). Health Connect 우선, 없으면 센서, 수동 가능. 교육 시연이며 의료/운동 처방이 아닙니다.",
            "stepsSummaryIdle" to "로그인 후 오늘 걸음 수를 읽기/동기화할 수 있습니다",
            "stepsSummary" to "섭취 {intake} kcal · 실제 {actual} / 권장 {recommended} (차이 {gap}) · 소모 {burned} kcal (Δ {delta}) · {source}",
            "stepsSummaryNoActual" to "섭취 {intake} kcal · 권장 {recommended} (실제 걸음 없음)",
            "kcalRulerNeed" to "하루 권장 {target} kcal",
            "kcalBarIntake" to "섭취 {n} kcal",
            "kcalBarBurn" to "소모 {n} kcal",
            "kcalNetOver" to "순섭취 {net} kcal이 하루 권장 {target} kcal을 초과했습니다(초과 {over}).",
            "kcalNetUnder" to "순섭취 {net} kcal이 하루 권장 {target} kcal보다 적습니다(남은 {under}).",
            "kcalNetEqual" to "순섭취 {net} kcal이 하루 권장 {target} kcal과 거의 같습니다.",
            "kcalNetNoTarget" to "순섭취 {net} kcal(나이/성별 권장 열량 없음).",
            "kcalNetEmpty" to "당일 식사·운동 열량이 아직 없습니다.",
            "stepsRemainingNeed" to "권장까지 약 {n}걸음 더 필요합니다.",
            "stepsRemainingDone" to "권장 걸음에 도달(+{n}걸음).",
            "stepsRemainingExact" to "권장 걸음에 정확히 도달했습니다.",
            "stepsRemainingUnknown" to "권장 {recommended}걸음(실제 걸음 미동기화).",
            "stepsManualHint" to "수동 걸음 수",
            "stepsRefresh" to "걸음 읽기/동기화",
            "stepsSaveManual" to "수동 걸음 저장",
            "toastStepsSynced" to "걸음 수를 MySQL에 동기화(웹에서 확인 가능)",
            "toastStepsNeedLogin" to "먼저 로그인하세요",
            "toastStepsManualEmpty" to "걸음 수를 입력하세요",
            "mealCalendarHeading" to "식단 달력과 영양 대조",
            "mealCalendarNote" to "나이/성별 권장량과 비교합니다. 위 레시피를 고른 뒤 당일에 추가하세요. 막대=달성률(%), 추세=영양 차액(+초과/−부족). 교육 시연입니다.",
            "mealAdd" to "선택한 날짜에 추가",
            "mealServingsHint" to "분량",
            "mealNutrientHeading" to "당일 섭취 vs 권장(달성률 %)",
            "mealTrendHeading" to "영양 차액 추세(중앙선=권장)",
            "mealIntakeSeries" to "섭취 %",
            "mealTargetSeries" to "권장 100%",
            "mealChartEmpty" to "이 날의 식단이 없어 그래프를 그릴 수 없습니다.",
            "mealEmptyDay" to "이 날의 식단 기록이 없습니다.",
            "mealIdle" to "로그인 후 식단 달력과 영양 대조를 볼 수 있습니다",
            "mealTargetMeta" to "대조: {band}｜{gender}｜{date}",
            "mealCountLabel" to "{n}끼",
            "mealKcalPct" to "열량 달성 {n}%",
            "mealRemove" to "삭제",
            "mealEdit" to "편집",
            "mealSaveEdit" to "변경 저장",
            "mealCancelEdit" to "편집 취소",
            "mealMethodLink" to "만드는법 검색",
            "mealMethodLinkFail" to "만드는법 검색을 열 수 없습니다",
            "mealPickRecipeFirst" to "먼저 위 레시피를 선택하세요.",
            "mealAdded" to "식단에 추가했습니다.",
            "mealUpdated" to "식단을 수정했습니다.",
            "mealDeleted" to "삭제했습니다.",
            "mealBreakfast" to "아침",
            "mealLunch" to "점심",
            "mealDinner" to "저녁",
            "mealSnack" to "간식",
            "mealCustom" to "식사",
            "toastNeedCaptcha" to "왼쪽 그림 인증을 입력하세요(이메일 아님)",
            "toastCaptchaFail" to "그림 인증 실패 — 적용을 누르고 ipconfig 실제 IPv4를 확인",
            "toastCaptchaDns" to "DNS: 호스트를 해석할 수 없음. http://실제IPv4:8000 (ipconfig Wi‑Fi)을 입력하세요.",
            "toastCaptchaRefused" to "연결 거부. uvicorn --host 0.0.0.0:8000 및 방화벽 TCP 8000 필요.",
            "toastCaptchaTimeout" to "시간 초과. 같은 Wi‑Fi, 올바른 IP(여기선 192.168.66.x가 흔함, 192.168.1.23 아님), TCP 8000, uvicorn 0.0.0.0(127.0.0.1만 불가).",
            "toastCaptchaCleartext" to "평문 HTTP 차단. 앱은 cleartext 허용. http://(https 아님)와 LAN IP 사용.",
            "toastCaptchaDecode" to "서버 응답은 있으나 그림 디코드 실패. 「그림 바꾸기」 재시도. 지속 시 logcat HealthingCaptcha.",
            "toastServerSaved" to "서버 주소 적용, 인증 그림 불러오는 중",
            "toastServerEmpty" to "서버 주소를 입력하세요 (http://실제IPv4:8000, ipconfig)",
            "toastServerPlaceholder" to "192.168.x.x 는 예시입니다. PC의 실제 IPv4를 쓰세요(ipconfig). 같은 Wi-Fi, 방화벽 TCP 8000 허용.",
            "toastServerLoopback" to "실기에서 127.0.0.1/localhost는 불가(폰 자신). PC Wi‑Fi 실제 IPv4(예: http://192.168.66.30:8000)와 uvicorn --host 0.0.0.0 사용.",
            "toastServerUnreachable" to "연결 실패(그림이 비어 있음). 실제 IPv4 / 같은 Wi‑Fi / uvicorn --host 0.0.0.0 (127.0.0.1만 불가) / TCP 8000 확인.",
            "toastLoggedIn" to "로그인됨 — MySQL 데이터",
            "toastRegistered" to "MySQL에 계정 생성. 기본 정보를 저장하세요",
            "toastSavedProfile" to "기본 정보를 MySQL에 저장했습니다",
            "toastSavedRecord" to "MySQL에 저장. 웹과 앱이 같은 데이터를 봅니다",
            "toastCircleSaved" to "MySQL에 저장(글자 판단, 사진 없음)",
            "toastCircleBusy" to "분석 중…",
            "circleAnalyzingStool" to "대변: 분석 중…",
            "circleAnalyzingUrine" to "소변: 분석 중…",
            "toastCircleTimeoutKeep" to "시간 초과/실패: 화면의 대변/소변 문구는 갱신되지 않음(이전 판단 유지)",
            "toastFaceShot" to "얼굴/입술 촬영됨",
            "toastTongueShot" to "혀 촬영됨",
            "fallbackZh" to "(일부 내용은 중국어만 · 교육 시연)",
            "localeSuggest" to "기기 언어가 {lang}인 것 같습니다. 바꿀까요? (선택)",
            "localeSuggestSwitch" to "{lang}(으)로 전환",
            "localeSuggestKeep" to "현재 언어 유지",
        ),
    )

    fun t(lang: String, key: String): String {
        val code = if (lang in packs) lang else "zh"
        return packs[code]?.get(key) ?: packs["zh"]?.get(key) ?: key
    }

    /** Prefer res/values(-xx)/strings.xml for the active (or requested) locale. */
    fun t(context: Context, key: String): String {
        val name = resourceName(key)
        val id = context.resources.getIdentifier(name, "string", context.packageName)
        if (id != 0) {
            val value = context.getString(id)
            if (value.isNotBlank()) return value
        }
        return t(AppLocale.currentUiLang(context), key)
    }

    fun t(context: Context, lang: String, key: String): String {
        val localized = AppLocale.contextFor(context, lang)
        val name = resourceName(key)
        val id = localized.resources.getIdentifier(name, "string", localized.packageName)
        if (id != 0) {
            val value = localized.getString(id)
            if (value.isNotBlank()) return value
        }
        return t(lang, key)
    }

    /** 五臟六腑 display name for organ key (heart, liver, …) in UI lang. */
    fun organName(lang: String, organKey: String): String {
        val key = when (organKey) {
            "mingmen", "kidney_mingmen" -> "organ_mingmen"
            else -> "organ_$organKey"
        }
        val hit = t(lang, key)
        return if (hit == key) organKey else hit
    }

    fun organName(context: Context, organKey: String): String {
        val key = when (organKey) {
            "mingmen", "kidney_mingmen" -> "organ_mingmen"
            else -> "organ_$organKey"
        }
        val fromRes = t(context, key)
        return if (fromRes == key || fromRes.isBlank()) organName(AppLocale.currentUiLang(context), organKey)
        else fromRes
    }

    /** Map canonical Chinese nutrient key (full or short) → i18n key. */
    private fun nutrientI18nKey(raw: String): String? {
        val text = raw.trim()
        val short = text.replace(Regex("[（(][^）)]*[）)]"), "").trim()
        return when (text) {
            "每日熱量(大卡)", "每日熱量", "熱量(大卡)", "熱量" -> "nutrient_kcal"
            "膳食纖維(克)", "膳食纖維" -> "nutrient_fiber"
            "鈣(克)", "鈣" -> "nutrient_calcium"
            "鐵(克)", "鐵" -> "nutrient_iron"
            "鋅(克)", "鋅" -> "nutrient_zinc"
            "碘(克)", "碘" -> "nutrient_iodine"
            "硒(克)", "硒" -> "nutrient_selenium"
            "維生素B(克)", "維生素B" -> "nutrient_vitamin_b"
            "維生素C(克)", "維生素C" -> "nutrient_vitamin_c"
            "維生素D(克)", "維生素D" -> "nutrient_vitamin_d"
            "碳水化合物(克)", "碳水化合物" -> "nutrient_carb"
            "蛋白質(克)", "蛋白質" -> "nutrient_protein"
            "脂質(克)", "脂質" -> "nutrient_fat"
            "水分(克)", "水分" -> "nutrient_water"
            else -> when (short) {
                "每日熱量", "熱量" -> "nutrient_kcal"
                "膳食纖維" -> "nutrient_fiber"
                "鈣" -> "nutrient_calcium"
                "鐵" -> "nutrient_iron"
                "鋅" -> "nutrient_zinc"
                "碘" -> "nutrient_iodine"
                "硒" -> "nutrient_selenium"
                "維生素B" -> "nutrient_vitamin_b"
                "維生素C" -> "nutrient_vitamin_c"
                "維生素D" -> "nutrient_vitamin_d"
                "碳水化合物" -> "nutrient_carb"
                "蛋白質" -> "nutrient_protein"
                "脂質" -> "nutrient_fat"
                "水分" -> "nutrient_water"
                else -> null
            }
        }
    }

    fun nutrientLabel(lang: String, nutrientKey: String): String {
        val i18nKey = nutrientI18nKey(nutrientKey) ?: return nutrientKey
            .replace(Regex("[（(][^）)]*[）)]"), "").trim().ifBlank { nutrientKey }
        val hit = t(lang, i18nKey)
        return if (hit == i18nKey) {
            nutrientKey.replace(Regex("[（(][^）)]*[）)]"), "").trim().ifBlank { nutrientKey }
        } else hit
    }

    fun nutrientLabel(context: Context, nutrientKey: String): String {
        val i18nKey = nutrientI18nKey(nutrientKey)
            ?: return nutrientKey.replace(Regex("[（(][^）)]*[）)]"), "").trim().ifBlank { nutrientKey }
        val fromRes = t(context, i18nKey)
        return if (fromRes == i18nKey || fromRes.isBlank()) {
            nutrientLabel(AppLocale.currentUiLang(context), nutrientKey)
        } else fromRes
    }

    fun nutrientUnit(lang: String, nutrientKey: String): String {
        val code = if (lang in packs) lang else "zh"
        val text = nutrientKey.trim()
        val unit = Regex("[（(]([^）)]+)[）)]").find(text)?.groupValues?.getOrNull(1)?.trim().orEmpty()
        val short = text.replace(Regex("[（(][^）)]*[）)]"), "").trim()
        return when {
            unit == "大卡" || unit.equals("kcal", ignoreCase = true) || short == "每日熱量" || short == "熱量" ->
                if (code == "zh") "大卡" else "kcal"
            unit == "克" || unit.equals("g", ignoreCase = true) ->
                if (code == "zh") "克" else "g"
            else -> ""
        }
    }

    private fun formatNutrientAmount(raw: Double): String {
        if (!raw.isFinite()) return ""
        return if (kotlin.math.abs(raw) >= 1.0) {
            if (raw == raw.toLong().toDouble()) raw.toLong().toString()
            else String.format(java.util.Locale.US, "%.2f", raw).trimEnd('0').trimEnd('.')
        } else {
            String.format(java.util.Locale.US, "%.6f", raw).trimEnd('0').trimEnd('.')
        }
    }

    /** One summary token: 熱量(大卡) 842.3 / Calories (kcal) 842.3 */
    fun formatNutrientSummaryEntry(lang: String, nutrientKey: String, raw: Double): String {
        if (!raw.isFinite() || raw == 0.0) return ""
        val shown = formatNutrientAmount(raw)
        if (shown.isEmpty()) return ""
        val name = nutrientLabel(lang, nutrientKey)
        val unit = nutrientUnit(lang, nutrientKey)
        val code = if (lang in packs) lang else "zh"
        return when {
            unit.isEmpty() -> "$name $shown"
            code == "zh" -> "$name($unit) $shown"
            else -> "$name ($unit) $shown"
        }
    }

    private val nutrientSummaryOrder = listOf(
        "每日熱量(大卡)", "熱量(大卡)",
        "膳食纖維(克)", "鈣(克)", "鐵(克)", "鋅(克)", "碘(克)", "硒(克)",
        "維生素B(克)", "維生素C(克)", "維生素D(克)",
        "碳水化合物(克)", "蛋白質(克)", "脂質(克)", "水分(克)",
    )

    fun formatNutrientSummaryLine(lang: String, nutrients: org.json.JSONObject?): String {
        if (nutrients == null) return ""
        val parts = mutableListOf<String>()
        val seen = mutableSetOf<String>()
        for (key in nutrientSummaryOrder) {
            if (!nutrients.has(key)) continue
            seen.add(key)
            val part = formatNutrientSummaryEntry(lang, key, nutrients.optDouble(key, Double.NaN))
            if (part.isNotEmpty()) parts.add(part)
        }
        val keys = nutrients.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (key in seen) continue
            val part = formatNutrientSummaryEntry(lang, key, nutrients.optDouble(key, Double.NaN))
            if (part.isNotEmpty()) parts.add(part)
        }
        return parts.joinToString("、")
    }

    fun formatNutrientSummaryLine(context: Context, nutrients: org.json.JSONObject?): String {
        return formatNutrientSummaryLine(AppLocale.currentUiLang(context), nutrients)
    }

    fun mealSlotLabel(lang: String, slot: String): String {
        val key = when (slot.trim()) {
            "早餐" -> "mealBreakfast"
            "午餐" -> "mealLunch"
            "晚餐" -> "mealDinner"
            "點心" -> "mealSnack"
            "餐點" -> "mealCustom"
            else -> return slot
        }
        return t(lang, key)
    }

    fun mealSlotLabel(context: Context, slot: String): String {
        val key = when (slot.trim()) {
            "早餐" -> "mealBreakfast"
            "午餐" -> "mealLunch"
            "晚餐" -> "mealDinner"
            "點心" -> "mealSnack"
            "餐點" -> "mealCustom"
            else -> return slot
        }
        return t(context, key)
    }
}
