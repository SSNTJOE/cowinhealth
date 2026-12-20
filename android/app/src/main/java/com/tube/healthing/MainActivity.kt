package com.tube.healthing

import android.Manifest
import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.TextWatcher
import android.text.method.LinkMovementMethod
import android.util.Base64
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.AutoCompleteTextView
import android.widget.Button
import android.widget.EditText
import android.widget.Filter
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
// SearchLinks / BodyMap helpers used for labeled links + organ map UX
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.health.connect.client.PermissionController
import androidx.lifecycle.Lifecycle
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import com.tube.healthing.databinding.ActivityMainBinding
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.time.YearMonth
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding
    private val api by lazy { ApiClient("", context = this) }
    private var imageCapture: ImageCapture? = null
    private var faceFile: File? = null
    private var tongueFile: File? = null
    private var stoolFile: File? = null
    private var urineFile: File? = null
    private var alignKind = "face"
    private var pulseJson: String? = null
    private var female = false
    @Volatile private var captchaToken: String = ""
    private val cameraExecutor = Executors.newSingleThreadExecutor()
    private val http = okhttp3.OkHttpClient()
    private val prefs by lazy { getSharedPreferences("healthing", MODE_PRIVATE) }

    companion object {
        private const val CAPTCHA_TAG = "HealthingCaptcha"
    }

    /** Normalized email from last successful login/register (prefs-backed). */
    private var loggedInEmail: String = ""
    private var mstChartPayload: JSONObject? = null
    private var mstChartSelected: Int = 1
    private var mstChartLoading: Boolean = false
    private val langCodes = listOf("zh", "en", "ja", "ko")
    private val organPatterns = listOf(
        "heart_pattern" to "心",
        "liver_pattern" to "肝",
        "spleen_pattern" to "脾",
        "stomach_pattern" to "胃",
        "lung_pattern" to "肺",
        "kidney_pattern" to "腎",
        "gallbladder_pattern" to "膽",
        "large_intestine_pattern" to "大腸",
        "small_intestine_pattern" to "小腸",
        "bladder_pattern" to "膀胱",
        "uterus_pattern" to "子宮"
    )
    private var recipeRows: List<JSONObject> = emptyList()
    private var countryNames: List<String> = emptyList()
    private var loadedCountry = ""
    private var recipeLoadToken = 0
    /** True while a country recipe list request is in flight (web recipeListLoading parity). */
    @Volatile private var recipeListLoading = false
    /** In-memory country list cache (key = country|lang|byBody|scores|patterns). */
    private val recipeCountryCache = object : LinkedHashMap<String, List<JSONObject>>(8, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, List<JSONObject>>?): Boolean =
            size > 8
    }
    /** Invalidates in-flight global name searches so they cannot rewrite recipePick while editing. */
    private var recipeNameSearchGen = 0
    private var recipeEnsureToken = 0
    @Volatile private var recipeEnsureBusy = false
    private var recipeEnsureFollowUpName: String? = null
    /** Recipe ids already handed to schedule_recipe_column_backfill this session. */
    private val recipeBackfillQueuedIds = mutableSetOf<Int>()
    private val recipeUiHandler = Handler(Looper.getMainLooper())
    private var recipeNameSearchRunnable: Runnable? = null
    private var recipeEnsureRunnable: Runnable? = null
    /** Country recipe multi-column picker (replaces single-row dropdown after country select). */
    private var recipeGridDialog: AlertDialog? = null
    /** Custom dialog content — prefer over dialog.findViewById (can miss the setView root). */
    private var recipeGridRoot: View? = null
    private var recipeGridFilterQuery = ""
    /** Sticky grid status (error) when not loading and list is empty. */
    private var recipeGridErrorMessage: String? = null
    /**
     * When true, recipeCountry TextWatcher skips reload/grid open.
     * Used for programmatic fills (recipe lookup, catalog country correction).
     */
    private var suppressCountryRecipeReload = false
    private var lastScoresJson = ""
    private var lastPatternsJson = ""
    private var judgmentReady = false
    /** Last session JSON for rebinding advice / organ UI after language change. */
    private var lastSessionJson: JSONObject? = null
    /** Canonical zh circle-panel text; localize only when assigning to the view. */
    private var circlePanelZh = ""
    /** Face / tongue 「細部說明」 fold state (collapsed by default, like web). */
    private var faceDetailExpanded = false
    private var tongueDetailExpanded = false
    private var faceDetailZh = ""
    private var tongueDetailZh = ""
    private var selectedRecipeId = -1
    @Volatile private var recipeShowAllPasses = 0
    private var cameraProvider: ProcessCameraProvider? = null
    private var startingCamera = false
    private var cameraBindGeneration = 0
    /** True only while user armed a shoot preview; false after capture or when idle. */
    private var cameraWanted = false
    /** After a successful capture, keep live preview briefly, then restore the idle black window. */
    private var previewIdlePending = false
    private val previewIdleResetMs = 3000L
    private val previewIdleReset = Runnable { finishCapturePreviewToIdle() }
    private var flagAllergyOptions: List<String> = emptyList()
    private val stepsReader by lazy { StepsReader(this, prefs) }
    private var pendingStepsAction: String? = null
    private val mealSlotValues = listOf("早餐", "午餐", "晚餐", "點心", "餐點")
    private var mealSelectedDate: LocalDate = LocalDate.now()
    private var mealViewYear: Int = LocalDate.now().year
    private var mealViewMonth: Int = LocalDate.now().monthValue
    private var mealMonthData: JSONObject? = null
    private var mealTrendData: JSONObject? = null
    private var mealDayData: JSONObject? = null
    private val recipePickerCategories = listOf("餐點", "點心", "飲料")
    private val mealTrendDays = 90
    /** Optional user pick from recipe-grid create; blank → server auto-classify. */
    private var pendingRecipeCategory: String? = null
    private var mealEditId: Int? = null
    private var mealLoadToken = 0
    private var mealNearbyLat: Double? = null
    private var mealNearbyLng: Double? = null
    private var mealLocationAsked = false
    private val fusedLocationClient by lazy { LocationServices.getFusedLocationProviderClient(this) }

    private val permission = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            if (cameraWanted) startCamera()
        } else {
            cameraWanted = false
            Toast.makeText(this, "需要相機權限才能拍攝", Toast.LENGTH_LONG).show()
        }
    }

    private val locationPermission = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        val ok = grants[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            grants[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (ok) {
            readDeviceLocation { coords ->
                mealNearbyLat = coords?.first
                mealNearbyLng = coords?.second
                Thread { loadMealAffiliateCarousels(mealNearbyLat, mealNearbyLng) }.start()
            }
        } else {
            Thread { loadMealAffiliateCarousels(null, null) }.start()
        }
    }

    private val activityRecognitionPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            when (pendingStepsAction) {
                "sync" -> Thread { syncStepsFromDevice() }.start()
                else -> {}
            }
        } else {
            Toast.makeText(this, t("stepsNote"), Toast.LENGTH_LONG).show()
        }
        pendingStepsAction = null
    }

    private val healthConnectPermission = registerForActivityResult(
        PermissionController.createRequestPermissionResultContract()
    ) { granted ->
        if (granted.containsAll(stepsReader.healthConnectPermissions())) {
            Thread { syncStepsFromDevice(preferHc = true) }.start()
        } else {
            Thread { syncStepsFromDevice(preferHc = false) }.start()
        }
    }

    private val pulseLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) {
            pulseJson = result.data?.getStringExtra("pulse_json")
            val summary = result.data?.getStringExtra("organ_summary").orEmpty().ifBlank {
                try {
                    org.json.JSONObject(pulseJson ?: "{}").optString("organ_summary")
                } catch (_: Exception) {
                    ""
                }
            }
            binding.result.text = if (summary.isNotBlank()) {
                "脈診完成（教學參考，非診斷）\n$summary"
            } else {
                "脈診完成（已回傳寸關尺讀數）"
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val bootLang = currentLang()
        HealthFlags.inflateOptions(
            binding.conditionsGroup,
            HealthFlags.localizedConditionOptions(bootLang),
            columns = 2,
        )
        HealthFlags.inflateOptions(
            binding.allergiesGroup,
            HealthFlags.localizedAllergyOptions(bootLang),
            columns = 3,
        )
        CameraFacing.ensureDefaults(this)
        binding.preview.implementationMode = PreviewView.ImplementationMode.COMPATIBLE
        binding.preview.scaleType = PreviewView.ScaleType.FILL_CENTER
        showIdleBlackPreview()
        ensureLoginFieldsEditable()
        // Token is process-lifetime only; never unlock from a stale prefs email.
        if (!api.hasToken()) {
            clearLoggedInEmail()
        } else {
            loggedInEmail = DesignerAccess.normalizeEmail(
                prefs.getString(DesignerAccess.PREF_LOGGED_IN_EMAIL, null),
            )
        }
        refreshDesignerOnlyUi()
        val storedUrl = prefs.getString("base_url", null)
        val savedUrl = sanitizeBaseUrl(
            if (storedUrl.isNullOrBlank()) getString(R.string.default_base_url) else storedUrl,
        )
        binding.server.setText(savedUrl)
        if (savedUrl.isNotBlank()) {
            api.setBaseUrl(savedUrl)
        }
        binding.result.movementMethod = LinkMovementMethod.getInstance()
        binding.dietLink.movementMethod = LinkMovementMethod.getInstance()
        binding.acupointLink.movementMethod = LinkMovementMethod.getInstance()
        setupLanguageSpinner()
        setupRecipeSpinners()
        applyLangChrome()
        refreshSyndromeLegend()
        Thread { loadFlagOptions() }.start()
        val bmiWatcher = object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                refreshBmi()
            }
        }
        binding.height.addTextChangedListener(bmiWatcher)
        binding.weight.addTextChangedListener(bmiWatcher)
        refreshBmi()

        binding.serverApply.setOnClickListener {
            if (!rememberServer(showFeedback = true)) return@setOnClickListener
            Toast.makeText(this, t("toastServerSaved"), Toast.LENGTH_SHORT).show()
            Thread { refreshCaptcha() }.start()
            refreshAffiliateCarousel()
        }
        binding.captchaRefresh.setOnClickListener { Thread { refreshCaptcha() }.start() }
        if (savedUrl.isNotBlank() && !looksLikePlaceholderHost(savedUrl)) {
            Thread { refreshCaptcha() }.start()
            refreshAffiliateCarousel()
        }
        binding.login.setOnClickListener { Thread { login() }.start() }
        binding.register.setOnClickListener { Thread { register() }.start() }
        binding.saveProfile.setOnClickListener {
            val nickname = binding.nickname.text.toString()
            val birthYear = binding.birthYear.text.toString()
            val gender = selectedGender()
            val height = binding.height.text.toString()
            val weight = binding.weight.text.toString()
            val conditions = HealthFlags.selectedJson(binding.conditionsGroup)
            val allergies = HealthFlags.selectedJson(binding.allergiesGroup)
            Thread {
                saveProfile(nickname, birthYear, gender, height, weight, conditions, allergies)
            }.start()
        }
        binding.changePasswordButton.setOnClickListener { showChangePasswordDialog() }
        binding.shotFace.setOnClickListener { captureAligned("face") }
        binding.shotTongue.setOnClickListener { captureAligned("tongue") }
        binding.shotStool.setOnClickListener { captureAligned("stool") }
        binding.shotUrine.setOnClickListener { captureAligned("urine") }
        // Guides only — do not open camera until a shoot button is pressed.
        alignKind = CameraFacing.FACE
        applyAlignGuides(alignKind)
        binding.faceDetailToggle.setOnClickListener {
            if (!canShowDetailExpand()) return@setOnClickListener
            faceDetailExpanded = !faceDetailExpanded
            applyFaceTongueDetailVisibility()
        }
        binding.tongueDetailToggle.setOnClickListener {
            if (!canShowDetailExpand()) return@setOnClickListener
            tongueDetailExpanded = !tongueDetailExpanded
            applyFaceTongueDetailVisibility()
        }
        binding.openPulse.setOnClickListener {
            if (!canShowPulseMeasure()) return@setOnClickListener
            pulseLauncher.launch(Intent(this, PulseActivity::class.java))
        }
        binding.save.setOnClickListener { Thread { save() }.start() }
        binding.stepsRefresh.setOnClickListener { requestSyncSteps() }
        binding.stepsSaveManual.setOnClickListener { Thread { saveManualSteps() }.start() }
        binding.recipeEnsure.setOnClickListener { Thread { ensureTypedRecipe() }.start() }
        setupMealCalendar()
        binding.genderGroup.setOnCheckedChangeListener { _, checkedId ->
            female = checkedId == binding.genderFemale.id
            loadBodyImage()
        }
        // Show bundled 臟腑圖 immediately (server media is optional overlay source).
        loadBodyImage()
        // Camera permission is requested on first shoot press, not on enter.
    }

    override fun onResume() {
        super.onResume()
        // Re-assert designer gates after auth/account switch / returning from Pulse.
        refreshDesignerOnlyUi()
        // Restore preview only if user already armed a shoot session.
        if (cameraWanted &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            hideIdleBlackPreview()
            startCamera()
        } else {
            showIdleBlackPreview()
        }
    }

    override fun onPause() {
        val finishingCapture = previewIdlePending
        cancelPreviewIdleReset()
        if (finishingCapture) {
            cameraWanted = false
        }
        cameraBindGeneration += 1
        startingCamera = false
        cameraProvider?.unbindAll()
        imageCapture = null
        showIdleBlackPreview()
        super.onPause()
    }

    /** Release preview after a successful capture (or when user is idle). */
    private fun stopCameraSession() {
        cameraWanted = false
        cameraBindGeneration += 1
        startingCamera = false
        try {
            cameraProvider?.unbindAll()
        } catch (_: Exception) {
        }
        imageCapture = null
    }

    /** Idle camera window is the same black screen shown before the first shoot. */
    private fun showIdleBlackPreview() {
        binding.previewIdleCover.visibility = View.VISIBLE
        binding.preview.scaleX = 1f
        binding.preview.scaleY = 1f
    }

    private fun hideIdleBlackPreview() {
        binding.previewIdleCover.visibility = View.GONE
    }

    private fun cancelPreviewIdleReset() {
        previewIdlePending = false
        binding.preview.removeCallbacks(previewIdleReset)
    }

    /** Keep the live preview after capture; do not leave the still photo on the window. */
    private fun schedulePreviewIdleAfterCapture() {
        previewIdlePending = true
        binding.preview.removeCallbacks(previewIdleReset)
        binding.preview.postDelayed(previewIdleReset, previewIdleResetMs)
    }

    private fun finishCapturePreviewToIdle() {
        if (!previewIdlePending) return
        previewIdlePending = false
        stopCameraSession()
        showIdleBlackPreview()
    }

    private fun ensureLoginFieldsEditable() {
        listOf(
            binding.server,
            binding.email,
            binding.password,
            binding.captchaAnswer,
        ).forEach { field ->
            field.isEnabled = true
            field.isFocusable = true
            field.isFocusableInTouchMode = true
            field.isClickable = true
        }
    }

    /** True for docs placeholders like 192.168.x.x / x.x / 電腦區網IP. */
    private fun looksLikePlaceholderHost(raw: String): Boolean {
        val url = raw.trim()
        if (url.isBlank()) return false
        val host = extractHost(url) ?: return true
        val lower = host.lowercase()
        if (lower.contains("x.x") || lower.contains("lan-ip") || lower.contains("your-") ||
            lower.contains("example") || host.contains("電腦") || host.contains("區網")
        ) {
            return true
        }
        val parts = host.split('.')
        if (parts.any { p ->
                val t = p.trim()
                t.equals("x", true) || t == "*" || t.equals("xx", true) ||
                    t.equals("yyy", true) || t.equals("nnn", true)
            }
        ) {
            return true
        }
        return false
    }

    /** Phone cannot reach the PC via 127.0.0.1/localhost — that is the phone itself. */
    private fun looksLikeLoopbackHost(raw: String): Boolean {
        val host = extractHost(raw)?.lowercase() ?: return false
        return host == "127.0.0.1" || host == "localhost" || host == "::1" || host == "0.0.0.0"
    }

    private fun extractHost(raw: String): String? {
        val trimmed = raw.trim()
        if (trimmed.isBlank()) return null
        val withScheme = if ("://" in trimmed) trimmed else "http://$trimmed"
        return try {
            val uri = android.net.Uri.parse(withScheme)
            uri.host?.takeIf { it.isNotBlank() }
        } catch (_: Exception) {
            null
        }
    }

    private fun sanitizeBaseUrl(raw: String?): String {
        val url = raw?.trim()?.trimEnd('/') ?: ""
        if (url.isBlank()) return ""
        if (looksLikePlaceholderHost(url)) {
            prefs.edit().remove("base_url").apply()
            return ""
        }
        return url
    }

    private fun normalizeServerUrl(raw: String): String {
        var url = raw.trim().trimEnd('/')
        if (url.isBlank()) return ""
        if (!url.contains("://")) url = "http://$url"
        return url.trimEnd('/')
    }

    private fun rememberServer(showFeedback: Boolean = false): Boolean {
        val url = normalizeServerUrl(binding.server.text.toString())
        if (url.isBlank()) {
            if (showFeedback) {
                runOnUiThread {
                    Toast.makeText(this, t("toastServerEmpty"), Toast.LENGTH_LONG).show()
                }
            }
            return false
        }
        if (looksLikePlaceholderHost(url)) {
            runOnUiThread {
                Toast.makeText(this, t("toastServerPlaceholder"), Toast.LENGTH_LONG).show()
            }
            return false
        }
        if (looksLikeLoopbackHost(url)) {
            runOnUiThread {
                Toast.makeText(this, t("toastServerLoopback"), Toast.LENGTH_LONG).show()
            }
            return false
        }
        if (extractHost(url) == null) {
            runOnUiThread {
                Toast.makeText(this, t("toastServerEmpty"), Toast.LENGTH_LONG).show()
            }
            return false
        }
        runOnUiThread {
            if (binding.server.text.toString().trim().trimEnd('/') != url) {
                binding.server.setText(url)
            }
        }
        prefs.edit().putString("base_url", url).apply()
        api.setBaseUrl(url)
        return true
    }

    private fun friendlyNetworkError(e: Exception): String {
        val msg = (e.message ?: "")
        val lower = msg.lowercase()
        val cause = (e.cause?.message ?: "").lowercase()
        val blob = "$lower $cause ${e.javaClass.simpleName.lowercase()}"
        if (looksLikePlaceholderHost(binding.server.text.toString()) || blob.contains("192.168.x.x")) {
            return t("toastServerPlaceholder")
        }
        if (looksLikeLoopbackHost(binding.server.text.toString()) || blob.contains("127.0.0.1") ||
            blob.contains("localhost")
        ) {
            return t("toastServerLoopback")
        }
        val publicHost = !ApiClient.isPrivateLanUrl(binding.server.text.toString())
        if (blob.contains("captcha_dns") || blob.contains("unable to resolve host") ||
            blob.contains("unknownhost") || blob.contains("no address associated")
        ) {
            return if (publicHost) {
                t(
                    "無法解析 myhealthing.com（DNS）。請確認手機行動網路或 Wi‑Fi 可上網。",
                    "Cannot resolve myhealthing.com (DNS). Check that mobile data or Wi‑Fi can reach the internet.",
                    "myhealthing.com を解決できません（DNS）。モバイルデータまたは Wi‑Fi の接続を確認してください。",
                    "myhealthing.com을 확인할 수 없습니다(DNS). 모바일 데이터 또는 Wi‑Fi 연결을 확인하세요.",
                )
            } else t("toastCaptchaDns")
        }
        if (blob.contains("captcha_refused") || blob.contains("connection refused") ||
            blob.contains("econnrefused") || blob.contains("connectexception") ||
            blob.contains("failed to connect")
        ) {
            return if (publicHost) {
                t(
                    "無法連上 https://myhealthing.com。請確認手機可上網後再按「換一張圖」。",
                    "Could not connect to https://myhealthing.com. Check internet access, then tap New image.",
                    "https://myhealthing.com に接続できません。ネット接続を確認し、「画像を更新」を押してください。",
                    "https://myhealthing.com에 연결하지 못했습니다. 인터넷을 확인한 뒤 그림 바꾸기를 누르세요.",
                )
            } else t("toastCaptchaRefused")
        }
        if (blob.contains("captcha_timeout") || blob.contains("timed out") || blob.contains("timeout") ||
            blob.contains("network is unreachable")
        ) {
            return if (publicHost) {
                t(
                    "連線 https://myhealthing.com 逾時。請確認手機可上網後再按「換一張圖」。",
                    "Timed out reaching https://myhealthing.com. Check internet access, then tap New image.",
                    "https://myhealthing.com への接続がタイムアウトしました。ネット接続を確認し、「画像を更新」を押してください。",
                    "https://myhealthing.com 연결이 시간 초과되었습니다. 인터넷을 확인한 뒤 그림 바꾸기를 누르세요.",
                )
            } else t("toastCaptchaTimeout")
        }
        if (blob.contains("captcha_cleartext") || blob.contains("cleartext") || blob.contains("plaintext http")) {
            return t("toastCaptchaCleartext")
        }
        if (blob.contains("captcha_decode") || blob.contains("captcha_bad_json") ||
            blob.contains("decode") && blob.contains("captcha")
        ) {
            return t("toastCaptchaDecode")
        }
        if (blob.contains("unable to resolve") || blob.contains("failed to connect") ||
            blob.contains("connectexception")
        ) {
            return if (publicHost) {
                t(
                    "無法連上 https://myhealthing.com。請確認手機可上網。",
                    "Cannot reach https://myhealthing.com. Check that the phone is online.",
                    "https://myhealthing.com に接続できません。端末がオンラインか確認してください。",
                    "https://myhealthing.com에 연결할 수 없습니다. 휴대전화가 온라인인지 확인하세요.",
                )
            } else t("toastServerUnreachable")
        }
        return msg.takeIf { it.isNotBlank() && !it.startsWith("CAPTCHA_") } ?: t("toastCaptchaFail")
    }

    /** Strip data-URL prefix / whitespace; tolerate URL-safe and NO_WRAP base64. */
    private fun decodeCaptchaBase64(raw: String): Bitmap? {
        var b64 = raw.trim()
        if (b64.isEmpty()) return null
        val comma = b64.indexOf(',')
        if (b64.startsWith("data:", ignoreCase = true) && comma >= 0) {
            b64 = b64.substring(comma + 1).trim()
        }
        // Web may send data URI; API returns raw base64 — strip whitespace/newlines either way.
        b64 = b64.replace("\\s".toRegex(), "")
        val flags = intArrayOf(Base64.DEFAULT, Base64.NO_WRAP, Base64.URL_SAFE or Base64.NO_WRAP)
        var bytes: ByteArray? = null
        for (flag in flags) {
            try {
                bytes = Base64.decode(b64, flag)
                if (bytes != null && bytes.isNotEmpty()) break
            } catch (_: IllegalArgumentException) {
                bytes = null
            }
        }
        if (bytes == null || bytes.isEmpty()) {
            Log.w(CAPTCHA_TAG, "base64 decode failed len=${b64.length} head=${b64.take(24)}")
            return null
        }
        // PNG magic — reject HTML/JSON accident payloads early.
        if (bytes.size >= 8 &&
            !(bytes[0] == 0x89.toByte() && bytes[1] == 0x50.toByte() && bytes[2] == 0x4E.toByte())
        ) {
            Log.w(CAPTCHA_TAG, "decoded bytes not PNG magic size=${bytes.size} b0=${bytes[0].toInt() and 0xff}")
        }
        val opts = BitmapFactory.Options().apply { inPreferredConfig = Bitmap.Config.ARGB_8888 }
        val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts)
        if (bmp == null) {
            Log.w(CAPTCHA_TAG, "BitmapFactory returned null size=${bytes.size}")
        } else {
            Log.i(CAPTCHA_TAG, "decoded bitmap ${bmp.width}x${bmp.height} from ${bytes.size} bytes")
        }
        return bmp
    }

    private fun captchaErrorBitmap(message: String): Bitmap {
        val w = 400
        val h = 128
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        canvas.drawColor(Color.parseColor("#FFEBEE"))
        val border = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#C62828")
            style = Paint.Style.STROKE
            strokeWidth = 3f
        }
        canvas.drawRect(1.5f, 1.5f, w - 1.5f, h - 1.5f, border)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.parseColor("#B71C1C")
            textSize = 28f
            typeface = Typeface.DEFAULT_BOLD
            textAlign = Paint.Align.CENTER
        }
        val maxWidth = w - 24f
        val words = message.split(' ', '，', '。', '；', '\n')
        val lines = mutableListOf<String>()
        var line = ""
        for (word in words) {
            if (word.isBlank()) continue
            val candidate = if (line.isEmpty()) word else "$line $word"
            if (paint.measureText(candidate) <= maxWidth) {
                line = candidate
            } else {
                if (line.isNotEmpty()) lines.add(line)
                line = word
            }
        }
        if (line.isNotEmpty()) lines.add(line)
        if (lines.isEmpty()) lines.add(message.take(24))
        val shown = lines.take(3)
        var y = (h - shown.size * 34f) / 2f + 28f
        for (row in shown) {
            canvas.drawText(row, w / 2f, y, paint)
            y += 34f
        }
        return bmp
    }

    private fun showCaptchaFailure(message: String) {
        captchaToken = ""
        binding.captchaImage.clearColorFilter()
        binding.captchaImage.imageTintList = null
        binding.captchaImage.scaleType = ImageView.ScaleType.FIT_CENTER
        binding.captchaImage.setImageBitmap(captchaErrorBitmap(message))
        binding.captchaImage.contentDescription = message
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
    }

    private fun refreshCaptcha() {
        try {
            if (!rememberServer(showFeedback = true)) {
                runOnUiThread {
                    val msg = when {
                        binding.server.text.toString().isBlank() -> t("toastServerEmpty")
                        looksLikePlaceholderHost(binding.server.text.toString()) -> t("toastServerPlaceholder")
                        looksLikeLoopbackHost(binding.server.text.toString()) -> t("toastServerLoopback")
                        else -> t("toastCaptchaFail")
                    }
                    showCaptchaFailure(msg)
                }
                return
            }
            Log.i(CAPTCHA_TAG, "refresh baseUrl=${binding.server.text}")
            val json = api.captcha()
            val token = json.optString("captcha_token")
            // Prefer image_base64 (API); accept aliases if a proxy rewrites JSON.
            var b64 = json.optString("image_base64")
            if (b64.isBlank()) b64 = json.optString("imageBase64")
            if (b64.isBlank()) b64 = json.optString("image")
            if (token.isBlank() || b64.isBlank()) {
                throw RuntimeException("CAPTCHA_BAD_JSON: token blank=${token.isBlank()} b64 blank=${b64.isBlank()}")
            }
            val bmp = decodeCaptchaBase64(b64)
                ?: throw RuntimeException("CAPTCHA_DECODE: BitmapFactory failed")
            if (bmp.width < 8 || bmp.height < 8) {
                throw RuntimeException("CAPTCHA_DECODE: bitmap too small ${bmp.width}x${bmp.height}")
            }
            captchaToken = token
            runOnUiThread {
                binding.captchaImage.clearColorFilter()
                binding.captchaImage.imageTintList = null
                binding.captchaImage.setColorFilter(null)
                binding.captchaImage.scaleType = ImageView.ScaleType.FIT_CENTER
                binding.captchaImage.setImageBitmap(bmp)
                binding.captchaImage.contentDescription = t("captcha")
                binding.captchaAnswer.setText("")
            }
            Log.i(CAPTCHA_TAG, "captcha ImageView updated ${bmp.width}x${bmp.height}")
        } catch (e: Exception) {
            Log.e(CAPTCHA_TAG, "refreshCaptcha failed: ${e.javaClass.simpleName} ${e.message}", e)
            val msg = friendlyNetworkError(e)
            runOnUiThread { showCaptchaFailure(msg) }
        }
    }

    private fun loadFlagOptions() {
        try {
            if (!rememberServer()) return
            val flags = api.flags(currentLang())
            runOnUiThread { applyFlagOptions(flags) }
        } catch (_: Exception) {
        }
    }

    private fun login() {
        try {
            if (!rememberServer(showFeedback = true)) return
            val answer = binding.captchaAnswer.text.toString().trim()
            val honeypot = binding.websiteUrl.text?.toString().orEmpty()
            if (captchaToken.isBlank() || answer.isBlank()) {
                runOnUiThread { Toast.makeText(this, t("toastNeedCaptcha"), Toast.LENGTH_SHORT).show() }
                return
            }
            val email = binding.email.text.toString()
            api.login(
                email,
                binding.password.text.toString(),
                captchaToken,
                answer,
                honeypot,
            )
            // Gate on the email used to authenticate before any advice/UI bind
            // (avoids stale prefs email unlocking designer UI for the new account).
            rememberLoggedInEmail(email)
            runCatching { api.updatePreferredLang(currentLang()) }
            val me = api.me(includeEmail = true)
            val flags = flagsOrNull()
            val serverEmail = DesignerAccess.normalizeEmail(
                me.optJSONObject("user")?.optString("email"),
            )
            if (serverEmail.isNotBlank()) rememberLoggedInEmail(serverEmail)
            runOnUiThread {
                applyFlagOptions(flags)
                refreshDesignerOnlyUi()
                applyUser(me.optJSONObject("user"), flags)
                Toast.makeText(this, t("toastLoggedIn"), Toast.LENGTH_SHORT).show()
                refreshRecipeChoices(keepSelection = false)
            }
            refreshTrend()
            loadLatestAdvice()
            refreshMealCalendar()
            // Pull device steps (HC / sensor) so calorie ruler burn bar can fill.
            requestSyncSteps()
            refreshCaptcha()
        } catch (e: Exception) {
            clearLoggedInEmail()
            refreshCaptcha()
            runOnUiThread {
                refreshDesignerOnlyUi()
                Toast.makeText(this, friendlyNetworkError(e), Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun register() {
        try {
            if (!rememberServer(showFeedback = true)) return
            val answer = binding.captchaAnswer.text.toString().trim()
            val honeypot = binding.websiteUrl.text?.toString().orEmpty()
            if (captchaToken.isBlank() || answer.isBlank()) {
                runOnUiThread { Toast.makeText(this, t("toastNeedCaptcha"), Toast.LENGTH_SHORT).show() }
                return
            }
            val email = binding.email.text.toString()
            val json = api.register(
                email,
                binding.password.text.toString(),
                captchaToken,
                answer,
                honeypot,
            )
            rememberLoggedInEmail(email)
            runCatching { api.updatePreferredLang(currentLang()) }
            val me = api.me(includeEmail = true)
            val flags = flagsOrNull()
            val serverEmail = DesignerAccess.normalizeEmail(
                me.optJSONObject("user")?.optString("email"),
            )
            if (serverEmail.isNotBlank()) rememberLoggedInEmail(serverEmail)
            runOnUiThread {
                applyFlagOptions(flags)
                refreshDesignerOnlyUi()
                applyUser(
                    me.optJSONObject("user") ?: JSONObject().put("user_id", json.optString("user_id")),
                    flags
                )
                Toast.makeText(this, t("toastRegistered"), Toast.LENGTH_LONG).show()
                refreshRecipeChoices(keepSelection = false)
            }
            refreshTrend()
            refreshMealCalendar()
            requestSyncSteps()
            refreshCaptcha()
        } catch (e: Exception) {
            clearLoggedInEmail()
            refreshCaptcha()
            runOnUiThread {
                refreshDesignerOnlyUi()
                Toast.makeText(this, friendlyNetworkError(e), Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun flagsOrNull(): JSONObject? =
        runCatching { api.flags(currentLang()) }.getOrNull()

    private fun applyFlagOptions(flags: JSONObject?) {
        val lang = currentLang()
        val keptConditions = JSONArray(HealthFlags.selectedJson(binding.conditionsGroup))
        val keptAllergies = JSONArray(HealthFlags.selectedJson(binding.allergiesGroup))
        val conditionOpts = HealthFlags.optionsFromJson(flags?.optJSONArray("conditions"))
        val conditionLocalized = if (conditionOpts.isNotEmpty()) {
            conditionOpts.map { FlagOption(it.value, HealthFlags.displayLabel(it, lang, "condition")) }
        } else {
            HealthFlags.localizedConditionOptions(lang)
        }
        HealthFlags.inflateOptions(binding.conditionsGroup, conditionLocalized, columns = 2)
        HealthFlags.apply(binding.conditionsGroup, keptConditions)
        val allergyRaw = flags?.optJSONArray("allergy_options")
            ?: flags?.optJSONArray("allergies")
        val allergyOpts = HealthFlags.optionsFromJson(allergyRaw)
        val consolidated = HealthFlags.consolidateAllergyOptions(
            allergyOpts.map { it.value }.ifEmpty { HealthFlags.ALLERGIES }
        )
        val byValue = allergyOpts.associateBy { it.value }
        val localized = consolidated.map { value ->
            val opt = byValue[value] ?: FlagOption(value, value)
            FlagOption(value = value, label = HealthFlags.displayLabel(opt, lang, "allergen"))
        }
        flagAllergyOptions = consolidated
        HealthFlags.inflateOptions(binding.allergiesGroup, localized, columns = 3)
        HealthFlags.apply(binding.allergiesGroup, keptAllergies)
    }

    private fun applyUser(user: JSONObject?, flags: JSONObject? = null) {
        if (user == null) return
        val preferred = jsonText(user, "preferred_lang")
        if (preferred in langCodes && preferred != currentLang()) {
            AppLocale.applyUiLang(this, preferred, explicit = true)
            val index = langCodes.indexOf(preferred).coerceAtLeast(0)
            binding.langSelect.setSelection(index)
        }
        binding.anon.text = t("anonPrefix") + user.optString("user_id")
        val emailFromUser = jsonText(user, "email")
        if (emailFromUser.isNotBlank()) {
            rememberLoggedInEmail(emailFromUser)
        }
        binding.nickname.setText(jsonText(user, "nickname"))
        binding.birthYear.setText(jsonText(user, "birth_year"))
        binding.height.setText(jsonText(user, "height"))
        binding.weight.setText(jsonText(user, "weight"))
        when (jsonText(user, "gender")) {
            "female" -> binding.genderFemale.isChecked = true
            "male" -> binding.genderMale.isChecked = true
            "other" -> binding.genderOther.isChecked = true
            else -> binding.genderGroup.clearCheck()
        }
        applyLangChrome()
        // Re-apply localized flag options for current lang (API or builtin).
        applyFlagOptions(flags)
        HealthFlags.apply(binding.conditionsGroup, user.optJSONArray("conditions"))
        HealthFlags.apply(binding.allergiesGroup, user.optJSONArray("allergies"))
        female = jsonText(user, "gender") == "female"
        loadBodyImage()
        refreshBmi()
        refreshDesignerOnlyUi()
    }

    /**
     * Remember normalized logged-in email for designer-only UI (prefs + process).
     * Safe from background threads — does not touch views; call [refreshDesignerOnlyUi] on UI.
     */
    private fun rememberLoggedInEmail(raw: String) {
        loggedInEmail = DesignerAccess.normalizeEmail(raw)
        prefs.edit().putString(DesignerAccess.PREF_LOGGED_IN_EMAIL, loggedInEmail).apply()
    }

    /** Drop gate email (login failure / cold start without token / account wipe). */
    private fun clearLoggedInEmail() {
        loggedInEmail = ""
        prefs.edit().remove(DesignerAccess.PREF_LOGGED_IN_EMAIL).apply()
    }

    /** Logged-in designer account (email after auth only — never DEBUG alone). */
    private fun isDesignerAccount(): Boolean =
        DesignerAccess.canShowDesignerUi(api.hasToken(), loggedInEmail)

    /**
     * 寸關尺 entry: debug/test builds + [DesignerAccess.DESIGNER_EMAIL] only.
     * Release/production builds hide for everyone. PulseActivity backend stays.
     */
    private fun canShowPulseMeasure(): Boolean =
        DesignerAccess.canShowPulseUi(BuildConfig.DEBUG, api.hasToken(), loggedInEmail)

    /** 「細部說明」 folds: designer email only (any build). No Excel backup UI on App. */
    private fun canShowDetailExpand(): Boolean = isDesignerAccount()

    private fun refreshPulseButtonVisibility() {
        binding.openPulse.visibility =
            if (canShowPulseMeasure()) View.VISIBLE else View.GONE
    }

    /** Force-hide pulse + detail expands unless the logged-in email is designer. */
    private fun refreshDesignerOnlyUi() {
        refreshChangePasswordButton()
        refreshPulseButtonVisibility()
        applyFaceTongueDetailVisibility()
        refreshMstDeviationSection()
    }

    private fun refreshMstDeviationSection() {
        val allow = isDesignerAccount()
        binding.mstDeviationSection.visibility = if (allow) View.VISIBLE else View.GONE
        if (!allow) {
            mstChartPayload = null
            return
        }
        ensureMstDeviationChartsLoaded()
    }

    private fun ensureMstDeviationChartsLoaded() {
        if (!isDesignerAccount() || mstChartLoading) return
        if (mstChartPayload != null) {
            paintMstDeviationCharts()
            return
        }
        mstChartLoading = true
        binding.mstDeviationMeta.text = "載入 MST 差異統計…"
        Thread {
            try {
                val payload = api.mstDeviationCharts()
                runOnUiThread {
                    mstChartPayload = payload
                    mstChartLoading = false
                    paintMstDeviationCharts()
                }
            } catch (err: Exception) {
                runOnUiThread {
                    mstChartLoading = false
                    binding.mstDeviationMeta.text = "MST 圖載入失敗：${err.message ?: err}"
                }
            }
        }.start()
    }

    private fun paintMstDeviationCharts() {
        if (!isDesignerAccount()) {
            binding.mstDeviationSection.visibility = View.GONE
            return
        }
        val payload = mstChartPayload
        MstDeviationCharts.bindTabs(binding.mstDeviationTabs, mstChartSelected) { mst ->
            mstChartSelected = mst
            paintMstDeviationCharts()
        }
        val ok = MstDeviationCharts.seriesFor(payload, mstChartSelected, "符合")
        val bad = MstDeviationCharts.seriesFor(payload, mstChartSelected, "不符合")
        val sparse = MstDeviationCharts.seriesFor(payload, mstChartSelected, "樣本不足")
        fun hasKeys(obj: JSONObject?): Boolean = obj != null && obj.keys().hasNext()
        val showSparseFallback = !hasKeys(ok) && !hasKeys(bad) && hasKeys(sparse)
        binding.mstDeviationOkTitle.text =
            if (showSparseFallback) "MST$mstChartSelected · 樣本不足（累計）"
            else "MST$mstChartSelected · 符合"
        binding.mstDeviationBadTitle.text =
            if (showSparseFallback) "MST$mstChartSelected · 樣本不足（分系列）"
            else "MST$mstChartSelected · 不符合"
        val totals = payload?.optJSONObject("totals")
        val thresholds = payload?.optJSONObject("thresholds")
        binding.mstDeviationMeta.text =
            "累計：符合 ${totals?.optInt("符合") ?: 0}／不符合 ${totals?.optInt("不符合") ?: 0}" +
                "／樣本不足 ${totals?.optInt("樣本不足") ?: 0}" +
                "（CCT±${thresholds?.opt("similar_cct_delta_k") ?: "—"}K" +
                "，同儕≥${thresholds?.opt("peer_min_n") ?: "—"}）"
        val paintOk = if (showSparseFallback) sparse else ok
        val paintBad = if (showSparseFallback) sparse else bad
        MstDeviationCharts.paint(
            binding.mstDeviationOkChart,
            if (showSparseFallback) "樣本不足" else "符合",
            paintOk,
            null,
        )
        MstDeviationCharts.paint(
            binding.mstDeviationBadChart,
            if (showSparseFallback) "樣本不足" else "不符合",
            paintBad,
            null,
        )
        val hasAny = hasKeys(paintOk) || hasKeys(paintBad)
        binding.mstDeviationEmpty.visibility = if (hasAny) View.GONE else View.VISIBLE
    }

    private fun refreshBmi() {
        val height = binding.height.text.toString()
        val weight = binding.weight.text.toString()
        val lang = currentLang()
        binding.bmiLive.text = Bmi.formatDisplay(height, weight, lang)
        binding.bodyWeightOverlay.text = Bmi.formatOrganMapOverlay(
            height,
            weight,
            t("organMapWeight"),
            t("organMapTargetWeight"),
        )
    }

    private fun jsonText(user: JSONObject, key: String): String {
        if (!user.has(key) || user.isNull(key)) return ""
        val value = user.opt(key) ?: return ""
        val text = value.toString()
        return if (text == "null") "" else text
    }

    private fun selectedGender(): String {
        return when (binding.genderGroup.checkedRadioButtonId) {
            binding.genderFemale.id -> "female"
            binding.genderMale.id -> "male"
            binding.genderOther.id -> "other"
            else -> ""
        }
    }

    private fun startCamera(retry: Int = 0) {
        // TextureView works inside ScrollView; SurfaceView (PERFORMANCE) stays black.
        if (!lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return
        binding.preview.implementationMode = PreviewView.ImplementationMode.COMPATIBLE
        binding.preview.scaleType = PreviewView.ScaleType.FILL_CENTER
        if (!binding.preview.isAttachedToWindow) return
        if (binding.preview.width == 0 || binding.preview.height == 0) {
            binding.preview.post { startCamera(retry) }
            return
        }
        if (startingCamera && retry == 0) return
        startingCamera = true
        val generation = ++cameraBindGeneration
        val wantKind = alignKind
        val providerFuture = ProcessCameraProvider.getInstance(this)
        providerFuture.addListener({
            if (generation != cameraBindGeneration) {
                startingCamera = false
                return@addListener
            }
            if (!lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                startingCamera = false
                return@addListener
            }
            if (!binding.preview.isAttachedToWindow) {
                startingCamera = false
                return@addListener
            }
            if (binding.preview.width == 0 || binding.preview.height == 0) {
                startingCamera = false
                binding.preview.post { startCamera(retry) }
                return@addListener
            }
            try {
                val provider = providerFuture.get()
                cameraProvider = provider
                // Pulse uses front camera + screen green fill (no rear torch).
                try {
                    provider.unbindAll()
                } catch (_: Exception) {
                }
                var capture: ImageCapture? = null
                var bound = false
                val attempts = buildList {
                    add(null as android.util.Size?)
                    addAll(CameraBind.trySizes())
                }
                for (size in attempts) {
                    if (generation != cameraBindGeneration || alignKind != wantKind) break
                    val previewBuilder = Preview.Builder()
                    val captureBuilder = ImageCapture.Builder()
                    if (size != null) {
                        val selector = CameraBind.resolution(size)
                        previewBuilder.setResolutionSelector(selector)
                        captureBuilder.setResolutionSelector(selector)
                    }
                    val preview = previewBuilder.build()
                    hideIdleBlackPreview()
                    // Set surface before bind — more reliable for first front-camera open on OEMs.
                    preview.setSurfaceProvider(binding.preview.surfaceProvider)
                    capture = captureBuilder.build()
                    if (CameraBind.bindForCaptureKind(
                            this, provider, this, wantKind, preview, capture
                        ) != null
                    ) {
                        applyAlignGuides(wantKind)
                        bound = true
                        break
                    }
                }
                if (generation != cameraBindGeneration) {
                    startingCamera = false
                    return@addListener
                }
                imageCapture = if (bound) capture else null
                if (!bound) {
                    val wantFront = CameraFacing.isFront(this, wantKind)
                    // Front lens often needs a short HAL warm-up on first open after cold start.
                    if (wantFront && retry < 4) {
                        startingCamera = false
                        binding.preview.postDelayed({
                            if (lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) &&
                                alignKind == wantKind
                            ) {
                                startCamera(retry + 1)
                            }
                        }, 180L * (retry + 1))
                        return@addListener
                    }
                    val lens = if (wantFront) "前置" else "後置"
                    Toast.makeText(
                        this,
                        "打不開${lens}鏡頭（${wantKind}）。模擬器請檢查 Front/Back camera 設定。",
                        Toast.LENGTH_LONG
                    ).show()
                    showIdleBlackPreview()
                }
            } catch (e: Exception) {
                imageCapture = null
                if (CameraFacing.isFront(this, wantKind) && retry < 4) {
                    startingCamera = false
                    binding.preview.postDelayed({
                        if (lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                            startCamera(retry + 1)
                        }
                    }, 180L * (retry + 1))
                    return@addListener
                }
                Toast.makeText(this, e.message ?: "無法開啟鏡頭", Toast.LENGTH_LONG).show()
                showIdleBlackPreview()
            } finally {
                if (generation == cameraBindGeneration) {
                    startingCamera = false
                }
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun showAlign(kind: String) {
        val previousKind = alignKind
        val previousFacing = CameraFacing.facingString(this, previousKind)
        alignKind = CameraFacing.normalize(kind)
        applyAlignGuides(alignKind)
        val facingChanged = previousFacing != CameraFacing.facingString(this, alignKind)
        val kindChanged = previousKind != alignKind
        cameraWanted = true
        cancelPreviewIdleReset()
        hideIdleBlackPreview()
        // Rebind when mode/lens changes, or when preview was never bound / was released.
        if (facingChanged || kindChanged || imageCapture == null) {
            startCamera()
        }
    }

    private fun applyAlignGuides(kind: String) {
        val mode = CameraFacing.normalize(kind)
        val face = mode == CameraFacing.FACE
        val tongue = mode == CameraFacing.TONGUE
        val circle = mode == CameraFacing.STOOL || mode == CameraFacing.URINE
        binding.faceGuide.visibility = if (face) View.VISIBLE else View.GONE
        binding.tongueGuide.visibility = if (tongue) View.VISIBLE else View.GONE
        binding.circleGuide.visibility = if (circle) View.VISIBLE else View.GONE
        // Face / tongue / circle use digital preview zoom around center.
        val zoom = when {
            face -> FaceFrame.PREVIEW_ZOOM
            tongue -> TongueFrame.PREVIEW_ZOOM
            circle -> CircleFrame.PREVIEW_ZOOM
            else -> 1f
        }
        binding.preview.scaleX = zoom
        binding.preview.scaleY = zoom
        refreshAlignHint(mode)
    }

    /** Camera overlay guide copy under the shot buttons (matches web #align-hint). */
    private fun refreshAlignHint(kind: String = alignKind) {
        val mode = CameraFacing.normalize(kind)
        val key = when (mode) {
            CameraFacing.TONGUE -> "alignHintTongue"
            CameraFacing.STOOL -> "alignHintStool"
            CameraFacing.URINE -> "alignHintUrine"
            else -> "alignHintFace"
        }
        binding.circleNote.text = t(key)
        binding.circleNote.visibility = View.VISIBLE
    }

    private fun captureAligned(kind: String) {
        val mode = CameraFacing.normalize(kind)
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            != PackageManager.PERMISSION_GRANTED
        ) {
            cameraWanted = true
            alignKind = mode
            applyAlignGuides(mode)
            permission.launch(Manifest.permission.CAMERA)
            Toast.makeText(this, t("alignReadyGeneric"), Toast.LENGTH_SHORT).show()
            return
        }
        // First press (or after prior capture closed the session): open/align only.
        if (alignKind != mode || imageCapture == null || !cameraWanted) {
            showAlign(mode)
            val message = when (mode) {
                CameraFacing.FACE -> t("alignReadyFace")
                CameraFacing.TONGUE -> t("alignReadyTongue")
                CameraFacing.STOOL -> t("alignReadyStool")
                CameraFacing.URINE -> t("alignReadyUrine")
                else -> t("alignReadyGeneric")
            }
            Toast.makeText(this, message, Toast.LENGTH_SHORT).show()
            return
        }
        capture(mode)
    }

    private fun capture(kind: String) {
        val mode = CameraFacing.normalize(kind)
        val capture = imageCapture ?: run {
            cameraWanted = true
            startCamera()
            val lens = if (CameraFacing.isFront(this, mode)) "前置" else "後置"
            Toast.makeText(this, "鏡頭啟動中（$mode 用${lens}鏡頭），請稍候再按一次", Toast.LENGTH_SHORT).show()
            return
        }
        // Unique file per capture so re-shots cannot upload a stale cached JPEG.
        val file = File(cacheDir, "${mode}_${System.currentTimeMillis()}.jpg")
        val options = ImageCapture.OutputFileOptions.Builder(file).build()
        val previewW = binding.preview.width
        val previewH = binding.preview.height
        capture.takePicture(
            options,
            cameraExecutor,
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(outputFileResults: ImageCapture.OutputFileResults) {
                    when (mode) {
                        CameraFacing.FACE -> {
                            try {
                                FaceFrame.cropFileToVisiblePreview(file, previewW, previewH)
                            } catch (_: Exception) {
                            }
                            faceFile = file
                            // Same as website: analyze immediately; keep today’s other modalities on server.
                            Thread { submitModalityShot(CameraFacing.FACE, file) }.start()
                        }
                        CameraFacing.TONGUE -> {
                            try {
                                TongueFrame.cropFileToYellowFrame(file, previewW, previewH)
                            } catch (_: Exception) {
                            }
                            tongueFile = file
                            Thread { submitModalityShot(CameraFacing.TONGUE, file) }.start()
                        }
                        CameraFacing.STOOL, CameraFacing.URINE -> {
                            try {
                                // Match web captureCircleFrame: Lab must see yellow-circle ROI,
                                // not the full unzoomed JPEG (shadows lock class e.g. 黑色).
                                CircleFrame.cropFileToYellowCircle(file, previewW, previewH)
                            } catch (_: Exception) {
                            }
                            if (mode == CameraFacing.STOOL) stoolFile = file else urineFile = file
                            // Optimistic line before /api/record returns (judgment still waits on server).
                            runOnUiThread { showCircleAnalyzing(mode) }
                            // Same as website: analyze immediately; text only, no photo keep/display.
                            Thread { submitCircleShot(mode, file) }.start()
                        }
                    }
                    // Do not freeze the captured still on the camera window.
                    // About 3s later, return to the idle black screen. Judgment text stays.
                    runOnUiThread { schedulePreviewIdleAfterCapture() }
                }
                override fun onError(exception: ImageCaptureException) {
                    runOnUiThread { Toast.makeText(this@MainActivity, exception.message, Toast.LENGTH_LONG).show() }
                }
            }
        )
    }

    private fun saveProfile(
        nickname: String,
        birthYear: String,
        gender: String,
        height: String,
        weight: String,
        conditionsJson: String,
        allergiesJson: String
    ) {
        try {
            rememberServer()
            api.updateProfile(
                nickname,
                birthYear,
                gender,
                height,
                weight,
                conditionsJson,
                allergiesJson,
                preferredLang = currentLang(),
            )
            val me = api.me(includeEmail = true)
            val flags = flagsOrNull()
            runOnUiThread {
                applyFlagOptions(flags)
                applyUser(me.optJSONObject("user"), flags)
                refreshDesignerOnlyUi()
                synchronized(recipeCountryCache) { recipeCountryCache.clear() }
                Toast.makeText(this, t("toastSavedProfile"), Toast.LENGTH_SHORT).show()
                refreshRecipeChoices(keepSelection = true)
            }
            refreshMealCalendar()
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    /** Labeled button after login for every account, including normal users and the designer. */
    private fun refreshChangePasswordButton() {
        binding.changePasswordButton.visibility = if (api.hasToken()) View.VISIBLE else View.GONE
    }

    private fun showChangePasswordDialog() {
        if (!api.hasToken()) {
            Toast.makeText(this, t("toastStepsNeedLogin"), Toast.LENGTH_SHORT).show()
            return
        }
        val view = layoutInflater.inflate(R.layout.dialog_change_password, null)
        val note = view.findViewById<TextView>(R.id.changePasswordDialogNote)
        val currentInput = view.findViewById<EditText>(R.id.dialogCurrentPassword)
        val newInput = view.findViewById<EditText>(R.id.dialogNewPassword)
        val confirmInput = view.findViewById<EditText>(R.id.dialogNewPasswordConfirm)
        note.text = t("changePasswordNote")
        currentInput.hint = t("currentPassword")
        newInput.hint = t("newPassword")
        confirmInput.hint = t("newPasswordConfirm")
        val dialog = AlertDialog.Builder(this)
            .setTitle(t("changePasswordHeading"))
            .setView(view)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(t("changePasswordBtn"), null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val currentPassword = currentInput.text.toString()
                val newPassword = newInput.text.toString()
                val newPasswordConfirm = confirmInput.text.toString()
                if (currentPassword.isBlank()) {
                    Toast.makeText(this, t("changePasswordNeedCurrent"), Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                if (newPassword.length < 6) {
                    Toast.makeText(this, t("passwordMinHint"), Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                if (newPassword != newPasswordConfirm) {
                    Toast.makeText(this, t("changePasswordMismatch"), Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                if (newPassword == currentPassword) {
                    Toast.makeText(this, t("changePasswordSame"), Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                AlertDialog.Builder(this)
                    .setMessage(t("changePasswordConfirm"))
                    .setNegativeButton(android.R.string.cancel, null)
                    .setPositiveButton(android.R.string.ok) { _, _ ->
                        dialog.dismiss()
                        Thread {
                            changePassword(currentPassword, newPassword, newPasswordConfirm)
                        }.start()
                    }
                    .show()
            }
        }
        dialog.show()
    }

    private fun changePassword(
        currentPassword: String,
        newPassword: String,
        newPasswordConfirm: String,
    ) {
        try {
            rememberServer()
            api.changePassword(currentPassword, newPassword, newPasswordConfirm)
            runOnUiThread {
                Toast.makeText(this, t("toastChangedPassword"), Toast.LENGTH_LONG).show()
            }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun pulseReady(raw: String?): Boolean {
        if (raw.isNullOrBlank()) return false
        return try {
            val json = org.json.JSONObject(raw)
            listOf(
                "left_cun_heavy", "left_cun_light",
                "left_guan_heavy", "left_guan_light",
                "left_chi_heavy", "left_chi_light",
                "right_cun_heavy", "right_cun_light",
                "right_guan_heavy", "right_guan_light",
                "right_chi_heavy", "right_chi_light"
            ).any { key -> json.has(key) && !json.isNull(key) }
        } catch (_: Exception) {
            false
        }
    }

    private fun selectedColorTemperatureK(): String = "auto"

    /** Silent device fingerprint for lighting calibration (never shown as a form). */
    private fun silentDeviceHint(): String {
        return listOf(
            "Android",
            Build.MANUFACTURER.orEmpty(),
            Build.MODEL.orEmpty(),
            Build.DEVICE.orEmpty(),
            "sdk=${Build.VERSION.SDK_INT}",
        ).joinToString("|")
    }

    /** Immediate face/tongue analyze; server keeps today's other modalities. */
    private fun submitModalityShot(kind: String, file: File) {
        try {
            rememberServer()
            runOnUiThread {
                Toast.makeText(
                    this,
                    if (kind == CameraFacing.FACE) t("toastFaceShot") else t("toastTongueShot"),
                    Toast.LENGTH_SHORT,
                ).show()
            }
            val json = api.submit(
                symptoms = binding.symptoms.text.toString(),
                discomfort = binding.discomfort.text.toString(),
                face = if (kind == CameraFacing.FACE) file else faceFile,
                tongue = if (kind == CameraFacing.TONGUE) file else tongueFile,
                pulseJson = if (pulseReady(pulseJson)) pulseJson else null,
                colorTemperatureK = selectedColorTemperatureK(),
                shotType = kind,
                shotFile = file,
                includePulse = pulseReady(pulseJson),
                deviceHint = silentDeviceHint(),
            )
            runOnUiThread {
                showDayResult(json, focusKind = kind)
                binding.result.text = pretty(json)
                bindAdvice(json)
                bindOrganSessionUi(json)
                refreshTrend()
                refreshRecipeChoices(keepSelection = true)
                binding.bodyImage.post {
                    Thread {
                        placeBodyOverlays(json)
                    }.start()
                }
            }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    /** Immediate stool/urine analyze via same /api/record → MySQL as the website. */
    private fun submitCircleShot(kind: String, file: File) {
        try {
            rememberServer()
            // Same endpoint/rules as web. Do NOT re-upload face/tongue on circle re-shot:
            // that re-runs heavy face/tongue grids, often exceeds phone timeouts, and leaves
            // circleResult on the previous line (catch path does not rewrite UI).
            // Circle path: light body (no pulse/face/tongue) + small JPEG; judgment text
            // still appears only after /api/record returns.
            val json = api.submitCircle(
                symptoms = binding.symptoms.text.toString(),
                discomfort = binding.discomfort.text.toString(),
                colorTemperatureK = selectedColorTemperatureK(),
                shotType = kind,
                shotFile = file,
                deviceHint = silentDeviceHint(),
            )
            // Do not keep stool/urine photo for display.
            if (kind == CameraFacing.STOOL) stoolFile = null
            if (kind == CameraFacing.URINE) urineFile = null
            runOnUiThread {
                applyCircleShotResult(json, kind)
            }
        } catch (e: Exception) {
            // Must clear 「分析中…」. Do not leave a stool/urine fail line when the
            // item was not successfully photographed/analyzed.
            val detail = friendlyNetworkError(e)
            runOnUiThread {
                clearCircleTransient(kind)
                Toast.makeText(
                    this,
                    t("toastCircleTimeoutFail") + "\n" + detail,
                    Toast.LENGTH_LONG,
                ).show()
            }
        }
    }

    /** Swap this modality line to 「分析中…」 immediately after capture (before network). */
    private fun showCircleAnalyzing(kind: String) {
        replaceCircleModalityLine(
            kind,
            if (kind == CameraFacing.URINE || kind == "urine") {
                t("circleAnalyzingUrine")
            } else {
                t("circleAnalyzingStool")
            },
        )
        Toast.makeText(this, t("toastCircleBusy"), Toast.LENGTH_SHORT).show()
    }

    /** Drop analyzing/fail text for this modality; keep real photographed judgments. */
    private fun clearCircleTransient(kind: String) {
        val focus = when (kind) {
            CameraFacing.URINE, "urine" -> "urine"
            else -> "stool"
        }
        val panel = circlePanelZh.ifBlank { binding.circleResult.text?.toString().orEmpty() }
        val kept = panel.lineSequence()
            .map { it.trim() }
            .filter { it.isNotBlank() }
            .filter { !isTransientCircleStatus(it) && !isPlaceholderJudgmentLine(it) }
            .filter { line ->
                when (focus) {
                    "urine" -> !line.startsWith("尿尿") || hasPhotographedJudgment(lastSessionJson, "urine")
                    else -> !line.startsWith("大便") || hasPhotographedJudgment(lastSessionJson, "stool")
                }
            }
            .toList()
        setCirclePanelText(kept.joinToString("\n"))
    }

    private fun isPlaceholderJudgmentLine(text: String): Boolean {
        val t = text.trim()
        if (t.isBlank()) return true
        return t.contains("分析失敗") ||
            t.contains("分析中") ||
            t.contains("尚無色調判斷") ||
            t.contains("請先登入") ||
            t.contains("請重拍") ||
            t.contains("analysis failed", ignoreCase = true) ||
            t.contains("retake", ignoreCase = true)
    }

    private fun hasPhotographedJudgment(json: JSONObject?, kind: String): Boolean {
        if (json == null) return false
        return when (kind) {
            "urine", "stool" -> StoolUrineJudge.briefCircleLine(json, kind).isNotBlank()
            "face" -> faceFinalConclusions(json).isNotEmpty()
            "tongue" -> tongueFinalConclusions(json).isNotEmpty()
            else -> false
        }
    }

    /** Force-replace one stool/urine line in the day panel (analyzing or fail). */
    private fun replaceCircleModalityLine(kind: String, lineText: String) {
        val focus = when (kind) {
            CameraFacing.URINE, "urine" -> "urine"
            else -> "stool"
        }
        val panel = circlePanelZh.ifBlank { binding.circleResult.text?.toString().orEmpty() }
        val merged = linkedMapOf<String, String>()
        panel.lineSequence().forEach { line ->
            val t = line.trim()
            when {
                t.startsWith("舌質") -> merged["tongue_body"] = t
                t.startsWith("舌苔") -> merged["tongue_coat"] = t
                t.startsWith("大便") -> if (focus != "stool") merged["stool"] = t
                t.startsWith("尿尿") -> if (focus != "urine") merged["urine"] = t
                t.startsWith("脈") -> merged["pulse"] = t
            }
        }
        merged[focus] = lineText
        setCirclePanelText(
            listOfNotNull(
                merged["tongue_body"], merged["tongue_coat"],
                merged["stool"], merged["urine"], merged["pulse"],
            ).joinToString("\n"),
        )
    }

    /** Force-replace this modality line from live /api/record (like web lastDayLines). */
    private fun applyCircleShotResult(json: JSONObject, kind: String) {
        // Live /api/record wins (same as web lastDayLines after loadRecords skipResult).
        val focus = when (kind) {
            CameraFacing.URINE, "urine" -> "urine"
            else -> "stool"
        }
        val forcedRaw = StoolUrineJudge.briefStatus(json, focus)
        val forced = if (isPlaceholderJudgmentLine(forcedRaw) || !hasPhotographedJudgment(json, focus)) {
            ""
        } else {
            forcedRaw
        }
        val hit = StoolUrineJudge.extractClass(StoolUrineJudge.noteForKind(json, focus))
        android.util.Log.i(
            "HealthingCircle",
            "record ok kind=$focus class=${hit?.id}|${hit?.label} line=$forced " +
                "dm=${json.optJSONObject("organ_health")?.optJSONObject("day_modalities")
                    ?.optJSONObject(focus)?.optString("color_label")}",
        )
        // Rebuild panel from JSON + forced live line; never keep prior modality string.
        showDayResult(json, focusKind = focus)
        lastSessionJson = json
        bindOrganSessionUi(json)
        val panel = circlePanelZh.ifBlank { binding.circleResult.text?.toString().orEmpty() }
        val merged = linkedMapOf<String, String>()
        panel.lineSequence().forEach { line ->
            val t = line.trim()
            when {
                t.startsWith("臉") -> merged["face"] = t
                t.startsWith("舌質") -> merged["tongue_body"] = t
                t.startsWith("舌苔") -> merged["tongue_coat"] = t
                t.startsWith("大便") -> if (focus != "stool") merged["stool"] = t
                t.startsWith("尿尿") -> if (focus != "urine") merged["urine"] = t
                t.startsWith("脈") -> merged["pulse"] = t
            }
        }
        if (forced.isNotBlank()) merged[focus] = forced else merged.remove(focus)
        setCirclePanelText(
            listOfNotNull(
                merged["face"],
                merged["tongue_body"], merged["tongue_coat"],
                merged["stool"], merged["urine"], merged["pulse"],
            ).joinToString("\n"),
        )
        binding.circleResult.invalidate()
        binding.result.text = pretty(json)
        bindAdvice(json)
        bindOrganSessionUi(json)
        refreshTrend()
        refreshRecipeChoices(keepSelection = true)
        Toast.makeText(
            this,
            StoolUrineJudge.toastLine(json, focus),
            Toast.LENGTH_LONG,
        ).show()
        binding.bodyImage.post {
            Thread {
                placeBodyOverlays(json)
            }.start()
        }
    }

    /** Today's face/tongue/stool/urine/pulse short conclusions (match web day lines). */
    private fun dayPanelText(json: JSONObject, focusKind: String? = null): String {
        val lines = linkedMapOf<String, String>()
        val dm = json.optJSONObject("organ_health")?.optJSONObject("day_modalities")
        fun putLabel(key: String, tag: String) {
            val block = dm?.optJSONObject(key) ?: return
            val label = block.optString("color_label").trim()
            if (label.isNotBlank()) {
                lines[key] = if (label.startsWith(tag)) label else "$tag：$label"
            } else if (key == "pulse" && (block.optBoolean("present") || block.optJSONArray("findings") != null)) {
                lines[key] = "脈：已測"
            }
        }
        // Face: brief organ summary (肺實熱、腸胃實熱…); tongue: final 舌質／舌苔 only.
        faceFinalConclusions(json).firstOrNull()?.let { lines["face"] = it }
        StoolUrineJudge.panelText(json).lineSequence().forEach { line ->
            val t = line.trim()
            when {
                t.startsWith("大便") -> lines["stool"] = t
                t.startsWith("尿尿") -> lines["urine"] = t
            }
        }
        if (!lines.containsKey("stool")) {
            StoolUrineJudge.findingLine(json, "stool")?.let { lines["stool"] = it }
                ?: putLabel("stool", "大便")
        }
        if (!lines.containsKey("urine")) {
            StoolUrineJudge.findingLine(json, "urine")?.let { lines["urine"] = it }
                ?: putLabel("urine", "尿尿")
        }
        // Drop stool/urine placeholders when that item was not photographed.
        listOf("stool", "urine").forEach { key ->
            val line = lines[key]
            if (line != null && (isPlaceholderJudgmentLine(line) || !hasPhotographedJudgment(json, key))) {
                lines.remove(key)
            }
        }
        // Just-captured modality produces a line only when analysis actually returned a judgment.
        when (focusKind) {
            CameraFacing.FACE, "face" ->
                faceFinalConclusions(json).firstOrNull()?.let { lines["face"] = it }
            CameraFacing.STOOL, "stool" -> {
                val status = StoolUrineJudge.briefStatus(json, "stool")
                if (!isPlaceholderJudgmentLine(status) && hasPhotographedJudgment(json, "stool")) {
                    lines["stool"] = status
                }
            }
            CameraFacing.URINE, "urine" -> {
                val status = StoolUrineJudge.briefStatus(json, "urine")
                if (!isPlaceholderJudgmentLine(status) && hasPhotographedJudgment(json, "urine")) {
                    lines["urine"] = status
                }
            }
        }
        putLabel("pulse", "脈")
        if (dm?.optJSONObject("pulse") != null && !lines.containsKey("pulse")) {
            lines["pulse"] = "脈：已測"
        }
        val tongueLines = tongueFinalConclusions(json)
        // Designer-only MST row on face judgment panel (normal users: silent store only).
        val mstLine = if (isDesignerAccount()) {
            val mst = json.optInt("mst", 0).takeIf { it in 1..10 }
                ?: mstFromFaceLab(
                    json.optJSONObject("face_grid")
                        ?.optJSONObject("complexion")
                        ?.optJSONObject("lab")
                        ?: json.optJSONObject("complexion")?.optJSONObject("lab"),
                )
            if (mst != null && (lines.containsKey("face") || focusKind == CameraFacing.FACE || focusKind == "face")) {
                "MST：$mst"
            } else {
                null
            }
        } else {
            null
        }
        return (
            listOfNotNull(lines["face"], mstLine) +
                tongueLines +
                listOfNotNull(lines["stool"], lines["urine"], lines["pulse"])
            ).joinToString("\n")
    }

    /** Restore today's day panel from MySQL organ_health (same as web). */
    private fun hydrateCircleResult(json: JSONObject) {
        val text = dayPanelText(json)
        if (text.isBlank()) return
        setCirclePanelText(text)
    }

    /**
     * Dedicated day judgment panel under stool/urine buttons.
     * Layout: activity_main.xml → @id/circleResult (TextView below @id/circleNote).
     * Re-shot of stool/urine always replaces that modality's line from the fresh API JSON.
     */
    private fun showDayResult(json: JSONObject, focusKind: String? = null) {
        val panel = binding.circleResult
        val prior = circlePanelZh.ifBlank { panel.text?.toString().orEmpty() }
        val lines = linkedMapOf<String, String>()
        val focusKey = when (focusKind) {
            CameraFacing.STOOL, "stool" -> "stool"
            CameraFacing.URINE, "urine" -> "urine"
            CameraFacing.FACE, "face" -> "face"
            CameraFacing.TONGUE, "tongue" -> "tongue"
            else -> null
        }
        val priorTongue = linkedMapOf<String, String>()
        var priorFace: String? = null
        prior.lineSequence().forEach { line ->
            val t = line.trim()
            when {
                // Keep brief face organ summary; drop legacy teaching / gate jargon.
                t.startsWith("臉") -> {
                    if (!t.contains("門檻") && !t.contains("局部對比") && t.length <= 64) {
                        priorFace = t
                    }
                }
                t.startsWith("舌質") -> priorTongue["body"] = t
                t.startsWith("舌苔") -> priorTongue["coat"] = t
                t.startsWith("舌") && isTongueRegionalFinding(t) -> Unit
                t.startsWith("舌") -> Unit
                t.startsWith("大便") -> if (focusKey != "stool" && !isPlaceholderJudgmentLine(t)) lines["stool"] = t
                t.startsWith("尿尿") -> if (focusKey != "urine" && !isPlaceholderJudgmentLine(t)) lines["urine"] = t
                t.startsWith("脈") -> lines["pulse"] = t
            }
        }
        dayPanelText(json, focusKind).lineSequence().forEach { line ->
            val t = line.trim()
            when {
                t.startsWith("臉") -> priorFace = t
                t.startsWith("舌質") -> priorTongue["body"] = t
                t.startsWith("舌苔") -> priorTongue["coat"] = t
                t.startsWith("大便") -> if (!isPlaceholderJudgmentLine(t)) lines["stool"] = t
                t.startsWith("尿尿") -> if (!isPlaceholderJudgmentLine(t)) lines["urine"] = t
                t.startsWith("脈") -> lines["pulse"] = t
            }
        }
        listOf("stool", "urine").forEach { key ->
            val line = lines[key]
            if (line != null && (isPlaceholderJudgmentLine(line) || !hasPhotographedJudgment(json, key))) {
                lines.remove(key)
            }
        }
        // Force fresh judgment for the modality just captured (never keep stale prior line).
        when (focusKey) {
            "face" -> priorFace = faceFinalConclusions(json).firstOrNull() ?: priorFace
            "stool" -> {
                val status = StoolUrineJudge.briefStatus(json, "stool")
                if (!isPlaceholderJudgmentLine(status) && hasPhotographedJudgment(json, "stool")) {
                    lines["stool"] = status
                } else {
                    lines.remove("stool")
                }
            }
            "urine" -> {
                val status = StoolUrineJudge.briefStatus(json, "urine")
                if (!isPlaceholderJudgmentLine(status) && hasPhotographedJudgment(json, "urine")) {
                    lines["urine"] = status
                } else {
                    lines.remove("urine")
                }
            }
            "tongue" -> {
                val fresh = tongueFinalConclusions(json)
                priorTongue.clear()
                fresh.forEach { line ->
                    when {
                        line.startsWith("舌質") -> priorTongue["body"] = line
                        line.startsWith("舌苔") -> priorTongue["coat"] = line
                    }
                }
            }
        }
        val mstLine = if (isDesignerAccount()) {
            val mst = json.optInt("mst", 0).takeIf { it in 1..10 }
                ?: mstFromFaceLab(
                    json.optJSONObject("face_grid")
                        ?.optJSONObject("complexion")
                        ?.optJSONObject("lab")
                        ?: json.optJSONObject("complexion")?.optJSONObject("lab"),
                )
            if (mst != null && (priorFace != null || focusKey == "face")) "MST：$mst" else null
        } else {
            null
        }
        val text = listOfNotNull(
            priorFace,
            mstLine,
            priorTongue["body"], priorTongue["coat"],
            lines["stool"], lines["urine"], lines["pulse"],
        ).joinToString("\n")
        if (text.isBlank()) {
            val fallback = when (focusKey) {
                "face" -> faceFinalConclusions(json).joinToString("\n")
                "stool", "urine" -> {
                val status = StoolUrineJudge.briefStatus(json, focusKey)
                if (isPlaceholderJudgmentLine(status) || !hasPhotographedJudgment(json, focusKey)) "" else status
            }
                "tongue" -> tongueFinalConclusions(json).joinToString("\n")
                else -> ""
            }
            if (fallback.isBlank()) {
                circlePanelZh = ""
                panel.visibility = View.GONE
                return
            }
            setCirclePanelText(fallback)
        } else {
            setCirclePanelText(text)
        }
        panel.post {
            val scroll = binding.root as? android.widget.ScrollView ?: return@post
            var y = 0
            var v: View? = panel
            while (v != null && v !== scroll) {
                y += v.top
                v = v.parent as? View
            }
            scroll.smoothScrollTo(0, (y - 24).coerceAtLeast(0))
        }
    }

    /** Brief stool/urine conclusions (same idea as pulse 五臟六腑簡結). */
    private fun prettyCircle(json: JSONObject, kind: String): String {
        val summary = StoolUrineJudge.summaryFromResult(json, kind)
        val finding = rewriteOilyShineFinding(StoolUrineJudge.findingLine(json, kind).orEmpty())
        val body = pretty(json)
        return if (!finding.isNullOrBlank() && !summary.contains(finding.take(8))) {
            "$summary\n$finding\n\n$body"
        } else {
            "$summary\n\n$body"
        }
    }

    private fun save() {
        // Face / tongue / stool / urine / 寸關尺 are all optional.
        // Server averages organ scores from measured modalities only.
        try {
            rememberServer()
            val hasPulse = pulseReady(pulseJson)
            val json = api.submit(
                symptoms = binding.symptoms.text.toString(),
                discomfort = binding.discomfort.text.toString(),
                face = faceFile,
                tongue = tongueFile,
                pulseJson = if (hasPulse) pulseJson else null,
                colorTemperatureK = selectedColorTemperatureK(),
                includePulse = hasPulse,
                deviceHint = silentDeviceHint(),
            )
            runOnUiThread {
                showDayResult(json)
                binding.result.text = pretty(json)
                bindAdvice(json)
                bindOrganSessionUi(json)
                refreshTrend()
                refreshRecipeChoices(keepSelection = true)
                binding.bodyImage.post {
                    Thread {
                        placeBodyOverlays(json)
                    }.start()
                }
            }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun loadBodyImage() {
        female = binding.genderFemale.isChecked ||
            (!binding.genderMale.isChecked && !binding.genderOther.isChecked && female)
        val name = if (female) "girl-body.png" else "boy-body.png"
        Thread {
            val bmp = decodeMediaBitmap(this, name, api::mediaUrl, http) ?: return@Thread
            runOnUiThread {
                binding.bodyImage.setImageBitmap(bmp)
                binding.bodyImage.contentDescription =
                    if (female) t("bodyAltGirl") else t("bodyAltBoy")
            }
        }.start()
    }

    private fun refreshTrend() {
        Thread {
            try {
                val data = api.records()
                runOnUiThread {
                    TrendCharts.bind(
                        binding.trendChart,
                        data.optJSONObject("trend"),
                        female,
                        binding.trendEmpty,
                        t("trendEmpty"),
                        context = this,
                        chartTitle = t("trendChartTitle"),
                        axisXTitle = t("trendAxisX"),
                        axisYTitle = t("trendAxisY"),
                    )
                }
            } catch (_: Exception) {
                runOnUiThread {
                    TrendCharts.bind(
                        binding.trendChart,
                        null,
                        female,
                        binding.trendEmpty,
                        t("trendEmpty"),
                        context = this,
                        chartTitle = t("trendChartTitle"),
                        axisXTitle = t("trendAxisX"),
                        axisYTitle = t("trendAxisY"),
                    )
                }
            }
        }.start()
    }

    private fun currentLang(): String = AppLocale.currentUiLang(this)

    private fun deviceUiLang(): String? = AppLocale.deviceUiLang()

    private fun acknowledgeLocaleSuggest(detected: String?) {
        if (detected.isNullOrBlank()) return
        prefs.edit().putString(AppLocale.KEY_SUGGEST_ACK, detected).apply()
    }

    private fun hideLocaleSuggest() {
        binding.localeSuggestBox.visibility = View.GONE
    }

    private fun maybeShowLocaleSuggest() {
        val detected = deviceUiLang()
        if (detected == null || detected == currentLang()) {
            hideLocaleSuggest()
            return
        }
        val ack = prefs.getString(AppLocale.KEY_SUGGEST_ACK, "") ?: ""
        if (ack == detected) {
            hideLocaleSuggest()
            return
        }
        val label = AppLocale.displayLabel(this, detected)
        // Tip copy in the suggested language (strings.xml) so the user can read the offer.
        binding.localeSuggestMsg.text =
            UiLang.t(this, detected, "localeSuggest").replace("{lang}", label)
        binding.localeSuggestSwitch.text =
            UiLang.t(this, detected, "localeSuggestSwitch").replace("{lang}", label)
        binding.localeSuggestKeep.text = UiLang.t(this, detected, "localeSuggestKeep")
        binding.localeSuggestBox.visibility = View.VISIBLE
    }

    private fun t(key: String): String = UiLang.t(this, key)

    private fun t(zh: String, en: String, ja: String, ko: String): String {
        return when (currentLang()) {
            "en" -> en
            "ja" -> ja
            "ko" -> ko
            else -> zh
        }
    }

    private fun applyLangChrome() {
        val lang = currentLang()
        binding.appSub.visibility = android.view.View.GONE
        binding.langLabel.text = t("langLabel")
        maybeShowLocaleSuggest()
        binding.server.hint = t("serverHint")
        binding.serverNote.visibility = android.view.View.GONE
        binding.serverApply.text = t("serverApply")
        binding.password.hint = t("password")
        binding.captchaNote.text = t("captchaNote")
        binding.captchaImage.contentDescription = t("captcha")
        binding.captchaRefresh.text = t("captchaRefresh")
        binding.captchaAnswer.hint = t("captcha")
        binding.login.text = t("login")
        binding.register.text = t("register")
        if (!binding.anon.text.toString().startsWith(t("anonPrefix")) &&
            binding.anon.text.toString().let { it == "尚未登入" || it == "Not signed in" || it == "未ログイン" || it == "로그인 안 됨" || it.isBlank() }
        ) {
            binding.anon.text = t("notLoggedIn")
        } else {
            val id = binding.anon.text.toString().substringAfter("：").substringAfter(": ").trim()
            if (id.isNotBlank() && id != t("notLoggedIn")) {
                binding.anon.text = t("anonPrefix") + id
            }
        }
        binding.profileHeading.text = t("profileHeading")
        binding.nickname.hint = t("nickname")
        binding.birthYear.hint = t("birthYear")
        binding.genderFemale.text = t("female")
        binding.genderMale.text = t("male")
        binding.genderOther.text = t("other")
        binding.height.hint = t("height")
        binding.weight.hint = t("weight")
        refreshBmi()
        binding.conditionsHeading.text = t("conditions")
        binding.allergiesHeading.text = t("allergies")
        binding.saveProfile.text = t("saveProfile")
        binding.changePasswordButton.text = t("changePasswordHeading")
        binding.symptoms.hint = t("symptoms")
        binding.discomfort.hint = t("discomfort")
        binding.cct2700.text = t("cct2700")
        binding.cct4200.text = t("cct4200")
        binding.cct6500.text = t("cct6500")
        binding.shotFace.text = t("shotFace")
        binding.shotTongue.text = t("shotTongue")
        binding.shotStool.text = t("shotStool")
        binding.shotUrine.text = t("shotUrine")
        binding.cameraPrivacyNote.text = t("cameraPrivacyNote")
        refreshAlignHint(alignKind)
        binding.openPulse.text = t("openPulse")
        refreshDesignerOnlyUi()
        binding.save.text = t("save")
        binding.bodyHeading.text = t("bodyHeading")
        binding.bodyNote.text = t("bodyNote")
        // Website shows #scores; keep the same organ-average grid on App.
        binding.organScoresHeading.text = t("organScoresHeading")
        binding.organScoresHeading.visibility = View.VISIBLE
        binding.organScores.visibility = View.VISIBLE
        binding.sessionSummaryHeading.text = t("sessionSummaryHeading")
        if (binding.sessionSummary.text.isNullOrBlank() ||
            binding.sessionSummary.text.toString() in setOf(
                "送出紀錄後會顯示今日總結（教學示範，非診斷）。",
                "Submit today’s record to see the session summary (teaching demo, not diagnosis).",
                "記録を送ると本日のまとめが表示されます（教材デモ、診断ではありません）。",
                "기록을 보내면 오늘 요약이 표시됩니다(교육 시연, 진단 아님).",
            )
        ) {
            binding.sessionSummary.text = t("sessionSummaryIdle")
        }
        binding.trendHeading.text = t("trendHeading")
        binding.trendNote.text = t("trendNote")
        binding.trendEmpty.text = t("trendEmpty")
        binding.affiliateCarouselLabel.text = t("affiliateCarouselLabel")
        binding.fitnessAffiliateCarouselLabel.text = t("fitnessAffiliateCarouselLabel")
        binding.mealNearbyAffiliateCarouselLabel.text = t("mealNearbyAffiliateLabel")
        binding.mealRecipeDestAffiliateCarouselLabel.text = t("mealRecipeDestAffiliateLabel")
        binding.affiliateDisclosure.text = t("affiliateDisclosure")
        refreshSyndromeLegend()
        binding.recipeHeading.text = t("recipeHeading")
        binding.recipeNote.text = ""
        binding.recipeNote.visibility = View.GONE
        val advice = t("recipeBodyAdvice")
        binding.recipeBodyAdvice.textOn = advice
        binding.recipeBodyAdvice.textOff = advice
        binding.recipeCountry.hint = t("countryHint")
        binding.recipePick.hint = t("recipeHint")
        binding.recipeEnsure.text = t("recipeEnsure")
        binding.stepsHeading.text = t("stepsHeading")
        binding.stepsNote.text = t("stepsNote")
        if (binding.stepsSummary.text.isNullOrBlank() ||
            binding.stepsSummary.text.toString() in setOf(
                "登入後可讀取／同步今日步數",
                "Sign in to read/sync today’s steps",
                "ログイン後に本日の歩数を読取／同期できます",
                "로그인 후 오늘 걸음을 읽기/동기화할 수 있습니다",
                "로그인 후 오늘 걸음 수를 읽기/동기화할 수 있습니다",
            )
        ) {
            binding.stepsSummary.text = t("stepsSummaryIdle")
        }
        binding.stepsManual.hint = t("stepsManualHint")
        binding.stepsRefresh.text = t("stepsRefresh")
        binding.stepsSaveManual.text = t("stepsSaveManual")
        binding.mealCalendarHeading.text = t("mealCalendarHeading")
        binding.mealCalendarNote.text = t("mealCalendarNote")
        binding.mealAdd.text = t("mealAdd")
        binding.mealServings.hint = t("mealServingsHint")
        binding.mealNutrientHeading.text = t("mealNutrientHeading")
        binding.mealTrendHeading.text = t("mealTrendHeading")
        applyMealSlotLabels()
        if (apiTokenMissing()) {
            binding.mealNutrientEmpty.text = t("mealIdle")
            binding.mealNutrientEmpty.visibility = View.VISIBLE
            clearMealCharts()
        }
        // silence unused warning for lang in case of future locale config
        @Suppress("UNUSED_EXPRESSION")
        lang
    }


    private fun setupMealCalendar() {
        applyMealSlotLabels()
        binding.mealMonthPrev.setOnClickListener {
            var m = mealViewMonth - 1
            var y = mealViewYear
            if (m < 1) {
                m = 12
                y -= 1
            }
            mealViewYear = y
            mealViewMonth = m
            Thread { loadMealMonthOnly() }.start()
        }
        binding.mealMonthNext.setOnClickListener {
            var m = mealViewMonth + 1
            var y = mealViewYear
            if (m > 12) {
                m = 1
                y += 1
            }
            mealViewYear = y
            mealViewMonth = m
            Thread { loadMealMonthOnly() }.start()
        }
        binding.mealAdd.setOnClickListener { Thread { addSelectedMeal() }.start() }
        showMealIdleState()
    }

    private fun applyMealSlotLabels() {
        val labels = listOf(
            t("mealBreakfast"),
            t("mealLunch"),
            t("mealDinner"),
            t("mealSnack"),
            t("mealCustom"),
        )
        val selected = binding.mealSlot.selectedItemPosition.coerceIn(0, mealSlotValues.lastIndex)
        binding.mealSlot.adapter = ArrayAdapter(
            this,
            android.R.layout.simple_spinner_dropdown_item,
            labels,
        )
        binding.mealSlot.setSelection(selected)
        syncMealEditChrome()
    }

    private fun mealSlotAllowsMultiple(slot: String): Boolean = slot.trim() == "餐點"

    private fun syncMealEditChrome() {
        binding.mealAdd.text = if (mealEditId != null) t("mealSaveEdit") else t("mealAdd")
    }

    private fun clearMealEditMode() {
        mealEditId = null
        syncMealEditChrome()
    }

    private fun beginMealEdit(meal: JSONObject) {
        val mealId = meal.optInt("meal_id", -1)
        if (mealId < 0) return
        mealEditId = mealId
        val slot = meal.optString("meal_slot")
        val slotIndex = mealSlotValues.indexOf(slot).coerceAtLeast(0)
        binding.mealSlot.setSelection(slotIndex.coerceIn(0, mealSlotValues.lastIndex))
        val servings = meal.optDouble("servings", 1.0)
        binding.mealServings.setText(
            if (servings == servings.toInt().toDouble()) servings.toInt().toString() else servings.toString(),
        )
        val recipeId = meal.optInt("recipe_id", -1)
        if (recipeId >= 0) {
            selectedRecipeId = recipeId
            binding.recipePick.setText(meal.optString("recipe_name"))
            val country = meal.optString("country")
            if (country.isNotBlank()) {
                setRecipeCountryProgrammatically(country)
            }
        }
        syncMealEditChrome()
        Toast.makeText(this, t("mealEdit"), Toast.LENGTH_SHORT).show()
    }

    private fun showMealIdleState() {
        binding.mealMonthLabel.text = "%04d-%02d".format(mealViewYear, mealViewMonth)
        binding.mealDayMeta.text = ""
        binding.mealList.removeAllViews()
        clearMealAffiliateCarousels()
        binding.mealNutrientEmpty.text = t("mealIdle")
        binding.mealNutrientEmpty.visibility = View.VISIBLE
        clearMealCharts()
        binding.mealCalendarGrid.removeAllViews()
    }

    private fun clearMealCharts() {
        val empty = t("mealIdle")
        MealNutrientCharts.bindIntakeBar(
            binding.mealIntakeChart,
            null,
            empty,
            t("mealIntakeSeries"),
            t("mealTargetSeries"),
            context = this,
            chartTitle = t("mealNutrientHeading"),
            axisYTitle = "%",
        )
        MealNutrientCharts.bindSurplusTrend(
            binding.mealTrendChart,
            null,
            null,
            empty,
            context = this,
            chartTitle = t("mealTrendHeading"),
            axisXTitle = t("mealNutrientTrendX"),
            axisYTitle = t("mealNutrientTrendY"),
        )
    }

    private fun bindMealCharts(day: JSONObject?, trendOrMonth: JSONObject?, emptyHint: String) {
        MealNutrientCharts.bindIntakeBar(
            binding.mealIntakeChart,
            day,
            emptyHint,
            t("mealIntakeSeries"),
            t("mealTargetSeries"),
            context = this,
            chartTitle = t("mealNutrientHeading"),
            axisYTitle = "%",
        )
        MealNutrientCharts.bindSurplusTrend(
            binding.mealTrendChart,
            trendOrMonth,
            day,
            emptyHint,
            context = this,
            chartTitle = t("mealTrendHeading"),
            axisXTitle = t("mealNutrientTrendX"),
            axisYTitle = t("mealNutrientTrendY"),
        )
    }

    private fun refreshMealCalendar() {
        if (apiTokenMissing()) {
            runOnUiThread { showMealIdleState() }
            return
        }
        val token = ++mealLoadToken
        try {
            rememberServer()
            val month = api.mealsMonth(mealViewYear, mealViewMonth)
            val trend = runCatching { api.mealsTrend(mealTrendDays) }.getOrNull()
            val day = api.mealsDay(mealSelectedDate.toString(), currentLang())
            if (token != mealLoadToken) return
            mealMonthData = month
            if (trend != null) mealTrendData = trend
            mealDayData = day
            runOnUiThread {
                if (token != mealLoadToken) return@runOnUiThread
                renderMealCalendarGrid()
                renderMealDay()
            }
        } catch (e: Exception) {
            if (token != mealLoadToken) return
            runOnUiThread {
                binding.mealNutrientEmpty.text = e.message ?: t("mealIdle")
                binding.mealNutrientEmpty.visibility = View.VISIBLE
            }
        }
    }

    private fun loadMealMonthOnly() {
        if (apiTokenMissing()) {
            runOnUiThread { showMealIdleState() }
            return
        }
        val token = ++mealLoadToken
        try {
            rememberServer()
            val month = api.mealsMonth(mealViewYear, mealViewMonth)
            if (token != mealLoadToken) return
            mealMonthData = month
            runOnUiThread {
                if (token != mealLoadToken) return@runOnUiThread
                renderMealCalendarGrid()
                bindMealCharts(mealDayData, mealTrendData ?: mealMonthData, t("mealChartEmpty"))
            }
        } catch (e: Exception) {
            if (token != mealLoadToken) return
            runOnUiThread {
                Toast.makeText(this, e.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun loadMealDayOnly() {
        if (apiTokenMissing()) return
        val token = ++mealLoadToken
        try {
            rememberServer()
            val day = api.mealsDay(mealSelectedDate.toString(), currentLang())
            if (token != mealLoadToken) return
            mealDayData = day
            runOnUiThread {
                if (token != mealLoadToken) return@runOnUiThread
                renderMealCalendarGrid()
                renderMealDay()
            }
        } catch (e: Exception) {
            if (token != mealLoadToken) return
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun renderMealCalendarGrid() {
        val grid = binding.mealCalendarGrid
        grid.removeAllViews()
        binding.mealMonthLabel.text = "%04d-%02d".format(mealViewYear, mealViewMonth)
        val dowLabels = when (currentLang()) {
            "en" -> listOf("M", "T", "W", "T", "F", "S", "S")
            "ja" -> listOf("月", "火", "水", "木", "金", "土", "日")
            "ko" -> listOf("월", "화", "수", "목", "금", "토", "일")
            else -> listOf("一", "二", "三", "四", "五", "六", "日")
        }
        val cellW = (resources.displayMetrics.widthPixels -
            TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 48f, resources.displayMetrics).toInt()) / 7
        fun addCell(view: View) {
            val lp = GridLayout.LayoutParams().apply {
                width = cellW
                height = ViewGroup.LayoutParams.WRAP_CONTENT
                setMargins(2, 2, 2, 2)
            }
            grid.addView(view, lp)
        }
        for (name in dowLabels) {
            addCell(TextView(this).apply {
                text = name
                gravity = Gravity.CENTER
                setTypeface(typeface, Typeface.BOLD)
                textSize = 12f
            })
        }
        val ym = YearMonth.of(mealViewYear, mealViewMonth)
        val first = ym.atDay(1)
        val startPad = (first.dayOfWeek.value + 6) % 7 // Monday-first
        for (i in 0 until startPad) {
            addCell(TextView(this).apply { text = "" })
        }
        val byDate = mutableMapOf<String, JSONObject>()
        val days = mealMonthData?.optJSONArray("days")
        if (days != null) {
            for (i in 0 until days.length()) {
                val d = days.optJSONObject(i) ?: continue
                byDate[d.optString("date")] = d
            }
        }
        val today = LocalDate.now().toString()
        for (dayNum in 1..ym.lengthOfMonth()) {
            val iso = "%04d-%02d-%02d".format(mealViewYear, mealViewMonth, dayNum)
            val info = byDate[iso]
            val hasMeals = info?.optBoolean("has_meals") == true
            val btn = TextView(this).apply {
                val pct = if (info == null || info.isNull("kcal_pct")) null
                else info.optDouble("kcal_pct")
                val meta = if (hasMeals) {
                    val count = t("mealCountLabel").replace("{n}", info?.optInt("meal_count", 0).toString())
                    val pctText = pct?.let {
                        val n = if (it == it.toInt().toDouble()) it.toInt().toString() else it.toString()
                        "\n" + t("mealKcalPct").replace("{n}", n)
                    }.orEmpty()
                    "\n$count$pctText"
                } else ""
                text = "$dayNum$meta"
                gravity = Gravity.CENTER
                textSize = 11f
                setPadding(4, 8, 4, 8)
                setBackgroundColor(
                    when {
                        iso == mealSelectedDate.toString() -> 0x332A6F97
                        iso == today -> 0x22F0A500.toInt()
                        hasMeals -> 0x222F6F4E
                        else -> 0x00000000
                    }
                )
                setOnClickListener {
                    mealSelectedDate = LocalDate.parse(iso)
                    mealViewYear = mealSelectedDate.year
                    mealViewMonth = mealSelectedDate.monthValue
                    Thread { loadMealDayOnly() }.start()
                }
            }
            addCell(btn)
        }
    }

    private fun renderMealDay() {
        val day = mealDayData
        binding.mealList.removeAllViews()
        if (day == null) {
            binding.mealDayMeta.text = ""
            clearMealAffiliateCarousels()
            binding.mealNutrientEmpty.text = t("mealIdle")
            binding.mealNutrientEmpty.visibility = View.VISIBLE
            clearMealCharts()
            return
        }
        binding.mealDayMeta.text = t("mealTargetMeta")
            .replace("{band}", day.optString("age_band"))
            .replace("{gender}", day.optString("gender"))
            .replace("{date}", day.optString("date", mealSelectedDate.toString()))
        val meals = day.optJSONArray("meals")
        if (meals == null || meals.length() == 0) {
            binding.mealList.addView(TextView(this).apply {
                text = t("mealEmptyDay")
                textSize = 13f
                setPadding(0, 8, 0, 8)
            })
        } else {
            for (i in 0 until meals.length()) {
                val meal = meals.optJSONObject(i) ?: continue
                val row = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(0, 4, 0, 4)
                }
                val nutrients = meal.optJSONObject("nutrients")
                val kcal = nutrients?.optDouble("每日熱量(大卡)", Double.NaN)
                val kcalText = if (kcal != null && !kcal.isNaN()) " · ${Math.round(kcal)} kcal" else ""
                val recipeName = meal.optString("recipe_name")
                val methodUrl = meal.optString("method_url").trim()
                val mainCol = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                }
                val slotLabel = UiLang.mealSlotLabel(this, meal.optString("meal_slot"))
                val main = TextView(this).apply {
                    text = "$slotLabel · $recipeName × ${meal.optDouble("servings", 1.0)}$kcalText"
                    textSize = 13f
                }
                mainCol.addView(main)
                if (recipeName.isNotBlank() && methodUrl.isNotBlank()) {
                    val methodLink = TextView(this).apply {
                        text = t("mealMethodLink")
                        textSize = 12f
                        setTextColor(0xFF1565C0.toInt())
                        paint.isUnderlineText = true
                        setPadding(0, 2, 0, 0)
                        // Open server-built URL as-is so disease/allergen −excludes stay intact
                        // (SearchLinks.shortenQuery would drop hard-filter tokens).
                        setOnClickListener {
                            try {
                                startActivity(
                                    Intent(Intent.ACTION_VIEW, Uri.parse(methodUrl))
                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                                )
                            } catch (_: ActivityNotFoundException) {
                                Toast.makeText(this@MainActivity, t("mealMethodLinkFail"), Toast.LENGTH_SHORT).show()
                            } catch (e: Exception) {
                                Toast.makeText(this@MainActivity, t("mealMethodLinkFail"), Toast.LENGTH_SHORT).show()
                            }
                        }
                    }
                    mainCol.addView(methodLink)
                }
                val actions = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                }
                // Edit control removed (HIRE-93): row edit button did nothing useful.
                val remove = Button(this).apply {
                    text = t("mealRemove")
                    setOnClickListener {
                        val mealId = meal.optInt("meal_id", -1)
                        if (mealId >= 0) Thread { deleteMealById(mealId) }.start()
                    }
                }
                actions.addView(remove)
                row.addView(mainCol)
                row.addView(actions)
                binding.mealList.addView(row)
            }
        }
        val hasTargets = day.optJSONObject("targets")?.length() ?: 0
        val hasMeals = (meals?.length() ?: 0) > 0
        val monthHasMeals = run {
            val days = mealMonthData?.optJSONArray("days")
            if (days == null) false
            else (0 until days.length()).any { days.optJSONObject(it)?.optBoolean("has_meals") == true }
        }
        if (hasTargets > 0 || hasMeals || monthHasMeals) {
            binding.mealNutrientEmpty.visibility = View.GONE
            bindMealCharts(day, mealTrendData ?: mealMonthData, t("mealChartEmpty"))
        } else {
            binding.mealNutrientEmpty.text = t("mealChartEmpty")
            binding.mealNutrientEmpty.visibility = View.VISIBLE
            bindMealCharts(null, null, t("mealChartEmpty"))
        }
        // Keep steps panel in sync when viewing today.
        if (day.optString("date") == todayIso()) {
            applyStepsDay(day, day.optString("steps_source", ""))
        }
        refreshMealAffiliateCarousels()
    }

    private fun clearMealAffiliateCarousels() {
        renderAffiliateCarousel(
            JSONArray(),
            binding.mealNearbyAffiliateCarouselLabel,
            binding.mealNearbyAffiliateCarouselScroll,
            binding.mealNearbyAffiliateCarouselTrack,
            t("mealNearbyAffiliateLabel"),
            cardBg = "#FBF6F0",
            titleColor = "#5C3B1D",
            ctaColor = "#8A5A2A",
        )
        renderAffiliateCarousel(
            JSONArray(),
            binding.mealRecipeDestAffiliateCarouselLabel,
            binding.mealRecipeDestAffiliateCarouselScroll,
            binding.mealRecipeDestAffiliateCarouselTrack,
            t("mealRecipeDestAffiliateLabel"),
            cardBg = "#F5F7FA",
            titleColor = "#243844",
            ctaColor = "#3D5A6C",
        )
    }

    private fun hasLocationPermission(): Boolean {
        val fine = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_COARSE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
        return fine || coarse
    }

    /** Device/system location only via Fused Location Provider — no map picker UI. */
    @SuppressLint("MissingPermission")
    private fun readDeviceLocation(onResult: (Pair<Double, Double>?) -> Unit) {
        if (!hasLocationPermission()) {
            onResult(null)
            return
        }
        fusedLocationClient.lastLocation
            .addOnSuccessListener { last ->
                if (last != null) {
                    onResult(last.latitude to last.longitude)
                    return@addOnSuccessListener
                }
                fusedLocationClient.getCurrentLocation(
                    Priority.PRIORITY_BALANCED_POWER_ACCURACY,
                    CancellationTokenSource().token,
                ).addOnSuccessListener { current ->
                    if (current != null) onResult(current.latitude to current.longitude)
                    else onResult(null)
                }.addOnFailureListener { onResult(null) }
            }
            .addOnFailureListener { onResult(null) }
    }

    private fun refreshMealAffiliateCarousels() {
        if (hasLocationPermission()) {
            readDeviceLocation { coords ->
                mealNearbyLat = coords?.first
                mealNearbyLng = coords?.second
                Thread { loadMealAffiliateCarousels(mealNearbyLat, mealNearbyLng) }.start()
            }
            return
        }
        if (!mealLocationAsked) {
            mealLocationAsked = true
            locationPermission.launch(
                arrayOf(
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION,
                ),
            )
            // Related destinations can load while the runtime prompt is up.
            Thread { loadMealAffiliateCarousels(null, null, nearbyOnly = false, relatedOnly = true) }.start()
            return
        }
        Thread { loadMealAffiliateCarousels(null, null) }.start()
    }

    private fun loadMealAffiliateCarousels(
        lat: Double?,
        lng: Double?,
        nearbyOnly: Boolean = false,
        relatedOnly: Boolean = false,
    ) {
        try {
            rememberServer()
            val recipeIds = mutableListOf<Int>()
            val meals = mealDayData?.optJSONArray("meals")
            if (meals != null) {
                for (i in 0 until meals.length()) {
                    val meal = meals.optJSONObject(i) ?: continue
                    val rid = meal.optInt("recipe_id", -1)
                    if (rid > 0 && rid !in recipeIds) recipeIds.add(rid)
                }
            }
            val nearby = if (relatedOnly) {
                JSONArray()
            } else {
                try {
                    api.nearbyAffiliates(lat, lng).optJSONArray("affiliates") ?: JSONArray()
                } catch (_: Exception) {
                    JSONArray()
                }
            }
            val related = if (nearbyOnly) {
                JSONArray()
            } else {
                try {
                    api.mealRelatedAffiliates(recipeIds).optJSONArray("affiliates") ?: JSONArray()
                } catch (_: Exception) {
                    JSONArray()
                }
            }
            runOnUiThread {
                if (!relatedOnly) {
                    renderAffiliateCarousel(
                        nearby,
                        binding.mealNearbyAffiliateCarouselLabel,
                        binding.mealNearbyAffiliateCarouselScroll,
                        binding.mealNearbyAffiliateCarouselTrack,
                        t("mealNearbyAffiliateLabel"),
                        cardBg = "#FBF6F0",
                        titleColor = "#5C3B1D",
                        ctaColor = "#8A5A2A",
                    )
                }
                if (!nearbyOnly) {
                    renderAffiliateCarousel(
                        related,
                        binding.mealRecipeDestAffiliateCarouselLabel,
                        binding.mealRecipeDestAffiliateCarouselScroll,
                        binding.mealRecipeDestAffiliateCarouselTrack,
                        t("mealRecipeDestAffiliateLabel"),
                        cardBg = "#F5F7FA",
                        titleColor = "#243844",
                        ctaColor = "#3D5A6C",
                    )
                }
            }
        } catch (_: Exception) {
            runOnUiThread { clearMealAffiliateCarousels() }
        }
    }

    private fun addSelectedMeal() {
        try {
            rememberServer()
            if (apiTokenMissing()) {
                runOnUiThread { Toast.makeText(this, t("toastStepsNeedLogin"), Toast.LENGTH_SHORT).show() }
                return
            }
            if (selectedRecipeId < 0) {
                runOnUiThread { Toast.makeText(this, t("mealPickRecipeFirst"), Toast.LENGTH_SHORT).show() }
                return
            }
            val slotIndex = binding.mealSlot.selectedItemPosition.coerceIn(0, mealSlotValues.lastIndex)
            val slot = mealSlotValues[slotIndex]
            val servings = binding.mealServings.text?.toString()?.trim()?.toDoubleOrNull() ?: 1.0
            val editingId = mealEditId
            val posted = if (editingId != null) {
                api.updateMeal(
                    editingId,
                    selectedRecipeId,
                    mealSelectedDate.toString(),
                    slot,
                    servings,
                    currentLang(),
                )
            } else {
                api.addMeal(
                    selectedRecipeId,
                    mealSelectedDate.toString(),
                    slot,
                    servings,
                    currentLang(),
                    replaceSlot = !mealSlotAllowsMultiple(slot),
                )
            }
            mealDayData = unwrapDay(posted) ?: posted.optJSONObject("day") ?: mealDayData
            val month = runCatching { api.mealsMonth(mealViewYear, mealViewMonth) }.getOrNull()
            if (month != null) mealMonthData = month
            runOnUiThread {
                clearMealEditMode()
                renderMealCalendarGrid()
                renderMealDay()
                Toast.makeText(
                    this,
                    if (editingId != null) t("mealUpdated") else t("mealAdded"),
                    Toast.LENGTH_SHORT,
                ).show()
            }
            refreshStepsSummaryOnly()
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun deleteMealById(mealId: Int) {
        try {
            rememberServer()
            val posted = api.deleteMeal(mealId, mealSelectedDate.toString())
            mealDayData = unwrapDay(posted) ?: posted.optJSONObject("day") ?: mealDayData
            val month = runCatching { api.mealsMonth(mealViewYear, mealViewMonth) }.getOrNull()
            if (month != null) mealMonthData = month
            runOnUiThread {
                if (mealEditId == mealId) clearMealEditMode()
                renderMealCalendarGrid()
                renderMealDay()
                Toast.makeText(this, t("mealDeleted"), Toast.LENGTH_SHORT).show()
            }
            refreshStepsSummaryOnly()
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun todayIso(): String = LocalDate.now().toString()

    private fun requestSyncSteps() {
        rememberServer()
        if (apiTokenMissing()) {
            Toast.makeText(this, t("toastStepsNeedLogin"), Toast.LENGTH_SHORT).show()
            return
        }
        // Prefer Health Connect permission flow when SDK is available.
        val client = stepsReader.healthConnectClientOrNull()
        if (client != null) {
            Thread {
                val granted = runCatching {
                    runBlocking { client.permissionController.getGrantedPermissions() }
                }.getOrDefault(emptySet())
                if (granted.containsAll(stepsReader.healthConnectPermissions())) {
                    syncStepsFromDevice(preferHc = true)
                } else {
                    runOnUiThread {
                        healthConnectPermission.launch(stepsReader.healthConnectPermissions())
                    }
                }
            }.start()
            return
        }
        if (Build.VERSION.SDK_INT >= 29 && !stepsReader.hasActivityRecognition()) {
            pendingStepsAction = "sync"
            activityRecognitionPermission.launch(Manifest.permission.ACTIVITY_RECOGNITION)
            return
        }
        Thread { syncStepsFromDevice(preferHc = false) }.start()
    }

    private fun apiTokenMissing(): Boolean = !api.hasToken()

    private fun unwrapDay(payload: JSONObject?): JSONObject? {
        if (payload == null) return null
        return payload.optJSONObject("day") ?: payload
    }

    private fun fetchStepsDay(): JSONObject? {
        val today = runCatching { api.activityToday(todayIso()) }.getOrNull()
        unwrapDay(today)?.let { return it }
        return unwrapDay(runCatching { api.mealsDay(todayIso(), currentLang()) }.getOrNull())
    }

    private fun syncStepsFromDevice(preferHc: Boolean = true) {
        try {
            rememberServer()
            var reading: StepsReader.Reading? = null
            if (preferHc) {
                reading = runBlocking { stepsReader.readHealthConnectToday() }
                if (reading?.steps == null && reading?.note == "permission_needed") {
                    runOnUiThread {
                        healthConnectPermission.launch(stepsReader.healthConnectPermissions())
                    }
                    return
                }
            }
            if (reading?.steps == null) {
                if (Build.VERSION.SDK_INT >= 29 && !stepsReader.hasActivityRecognition()) {
                    runOnUiThread {
                        pendingStepsAction = "sync"
                        activityRecognitionPermission.launch(Manifest.permission.ACTIVITY_RECOGNITION)
                    }
                    return
                }
                reading = stepsReader.readSensorToday()
            }
            val steps = reading?.steps
            if (steps != null) {
                val burned = reading?.burnedKcal ?: StepsReader.estimateBurned(steps)
                val posted = api.postSteps(
                    todayIso(),
                    steps,
                    reading?.source ?: "android_sensor",
                    burnedKcal = burned,
                )
                val day = unwrapDay(posted) ?: fetchStepsDay()
                runOnUiThread {
                    if (day != null) applyStepsDay(day, reading?.source ?: "android_sensor")
                    Toast.makeText(this, t("toastStepsSynced"), Toast.LENGTH_SHORT).show()
                }
            } else {
                // Still refresh intake ruler from meals even when steps are unavailable.
                refreshStepsSummaryOnly()
                val note = reading?.note.orEmpty()
                val msg = when (note) {
                    "permission_needed" -> t("stepsNote")
                    "no_sensor" -> t("stepsNote")
                    "no_reading" -> t("stepsNote")
                    "update_required" -> t("stepsNote")
                    else -> note.ifBlank { t("stepsNote") }
                }
                runOnUiThread {
                    Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                }
            }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun saveManualSteps() {
        try {
            rememberServer()
            if (apiTokenMissing()) {
                runOnUiThread { Toast.makeText(this, t("toastStepsNeedLogin"), Toast.LENGTH_SHORT).show() }
                return
            }
            val raw = binding.stepsManual.text?.toString()?.trim().orEmpty()
            val steps = raw.toIntOrNull()
            if (steps == null || steps < 0) {
                runOnUiThread { Toast.makeText(this, t("toastStepsManualEmpty"), Toast.LENGTH_SHORT).show() }
                return
            }
            val burned = StepsReader.estimateBurned(steps)
            val posted = api.postSteps(todayIso(), steps, "manual", burnedKcal = burned)
            val day = unwrapDay(posted) ?: fetchStepsDay()
            runOnUiThread {
                if (day != null) applyStepsDay(day, "manual")
                Toast.makeText(this, t("toastStepsSynced"), Toast.LENGTH_SHORT).show()
            }
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun refreshStepsSummaryOnly() {
        try {
            rememberServer()
            val day = fetchStepsDay()
            runOnUiThread {
                if (day != null) applyStepsDay(day, day.optString("steps_source", ""))
                else binding.stepsSummary.text = t("stepsSummaryIdle")
            }
        } catch (_: Exception) {
            runOnUiThread { binding.stepsSummary.text = t("stepsSummaryIdle") }
        }
    }

    private fun applyStepsDay(day: JSONObject, sourceHint: String) {
        // Match web: prefer calories_intake, else meal totals 每日熱量(大卡).
        val intakeRaw = when {
            day.has("calories_intake") && !day.isNull("calories_intake") ->
                day.optDouble("calories_intake", 0.0)
            else -> day.optJSONObject("totals")?.optDouble("每日熱量(大卡)", 0.0) ?: 0.0
        }
        val intake = Math.round(intakeRaw).toInt()
        val recommended = when {
            day.has("recommended_steps") && !day.isNull("recommended_steps") ->
                day.optInt("recommended_steps", 0)
            else -> {
                if (intake > 0) {
                    ((intake / StepsReader.KCAL_PER_STEP).toInt()).coerceIn(3000, 15000)
                } else 0
            }
        }
        val activity = day.optJSONObject("activity")
        val actual = when {
            day.has("actual_steps") && !day.isNull("actual_steps") -> day.optInt("actual_steps")
            activity != null && activity.has("actual_steps") && !activity.isNull("actual_steps") ->
                activity.optInt("actual_steps")
            else -> null
        }
        val gap = when {
            day.has("steps_gap") && !day.isNull("steps_gap") -> day.optInt("steps_gap")
            actual != null -> actual - recommended
            else -> null
        }
        val burned = when {
            day.has("burned_kcal") && !day.isNull("burned_kcal") -> day.optDouble("burned_kcal", 0.0)
            activity != null && activity.has("burned_kcal") && !activity.isNull("burned_kcal") ->
                activity.optDouble("burned_kcal", 0.0)
            actual != null -> StepsReader.estimateBurned(actual)
            else -> null
        }
        val target = when {
            day.has("calories_target") && !day.isNull("calories_target") ->
                day.optDouble("calories_target", 0.0).takeIf { it > 0 }
            else -> day.optJSONObject("targets")?.optDouble("每日熱量(大卡)", 0.0)?.takeIf { it > 0 }
        }
        val source = day.optString("steps_source", "").ifBlank {
            activity?.optString("source", "").orEmpty()
        }.ifBlank { sourceHint }.ifBlank { "—" }
        val burnedSafe = burned?.coerceAtLeast(0.0) ?: 0.0
        val net = Math.round((intake - burnedSafe) * 10.0) / 10.0
        val intakeLabel = if (intake > 0) {
            t("kcalBarIntake").replace("{n}", intake.toString())
        } else ""
        val burnLabel = if (burnedSafe > 0) {
            t("kcalBarBurn").replace("{n}", Math.round(burnedSafe).toString())
        } else ""
        val needLabel = if (target != null) {
            t("kcalRulerNeed").replace("{target}", Math.round(target).toString())
        } else ""
        binding.calorieRuler.bind(
            intake = intake.toFloat(),
            burn = burned?.toFloat(),
            need = target?.toFloat(),
            intakeText = intakeLabel,
            burnText = burnLabel,
            needText = needLabel,
        )
        binding.kcalNet.text = when {
            intake <= 0 && burnedSafe <= 0 -> t("kcalNetEmpty")
            target == null -> t("kcalNetNoTarget").replace("{net}", net.toString())
            else -> {
                val diff = Math.round((net - target) * 10.0) / 10.0
                when {
                    diff > 0 -> t("kcalNetOver")
                        .replace("{net}", net.toString())
                        .replace("{target}", Math.round(target).toString())
                        .replace("{over}", diff.toString())
                    diff < 0 -> t("kcalNetUnder")
                        .replace("{net}", net.toString())
                        .replace("{target}", Math.round(target).toString())
                        .replace("{under}", kotlin.math.abs(diff).toString())
                    else -> t("kcalNetEqual")
                        .replace("{net}", net.toString())
                        .replace("{target}", Math.round(target).toString())
                }
            }
        }
        if (actual == null) {
            binding.stepsSummary.text = t("stepsSummaryNoActual")
                .replace("{intake}", intake.toString())
                .replace("{recommended}", recommended.toString())
            binding.stepsRemaining.text = t("stepsRemainingUnknown")
                .replace("{recommended}", recommended.toString())
            binding.stepsProgress.progress = 0
        } else {
            val burnedText = burned?.let { String.format("%.1f", it) } ?: "—"
            val delta = burned?.let { Math.round((it - intake) * 10.0) / 10.0 }
            val deltaText = when {
                delta == null -> "—"
                delta > 0 -> "+$delta"
                else -> delta.toString()
            }
            val gapVal = gap ?: (actual - recommended)
            binding.stepsSummary.text = t("stepsSummary")
                .replace("{intake}", intake.toString())
                .replace("{actual}", actual.toString())
                .replace("{recommended}", recommended.toString())
                .replace("{gap}", gapVal.toString())
                .replace("{burned}", burnedText)
                .replace("{delta}", deltaText)
                .replace("{source}", source)
            val remain = recommended - actual
            binding.stepsRemaining.text = when {
                remain > 0 -> t("stepsRemainingNeed").replace("{n}", remain.toString())
                remain < 0 -> t("stepsRemainingDone").replace("{n}", (-remain).toString())
                else -> t("stepsRemainingExact")
            }
            val denom = maxOf(recommended, actual, 1)
            binding.stepsProgress.progress = ((100.0 * actual) / denom).toInt().coerceIn(0, 100)
            if (binding.stepsManual.text.isNullOrBlank()) {
                binding.stepsManual.setText(actual.toString())
            }
        }
    }

    private fun setupLanguageSpinner() {
        val labels = langCodes.map { AppLocale.displayLabel(this, it) }
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, labels)
        binding.langSelect.adapter = adapter
        val index = langCodes.indexOf(currentLang()).coerceAtLeast(0)
        binding.langSelect.setSelection(index)
        binding.langSelect.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                val code = langCodes.getOrNull(position) ?: "zh"
                if (code == currentLang() && AppLocale.isExplicit(this@MainActivity)) {
                    applyLangChrome()
                    return
                }
                acknowledgeLocaleSuggest(deviceUiLang())
                // Android 13+ per-app language + AppCompatDelegate for older APIs.
                AppLocale.applyUiLang(this@MainActivity, code, explicit = true)
                applyLangChrome()
                Thread {
                    runCatching { api.updatePreferredLang(code) }
                    val flags = flagsOrNull()
                    runOnUiThread { applyFlagOptions(flags) }
                    // Refetch meals + rebind session so recipe names / organ cards follow UI lang.
                    runCatching { refreshMealCalendar() }
                    runCatching { loadLatestAdvice() }
                }.start()
                lastSessionJson?.let { session ->
                    bindAdvice(session)
                    bindOrganSessionUi(session)
                    if (circlePanelZh.isNotBlank()) setCirclePanelText(circlePanelZh)
                    binding.bodyImage.post {
                        Thread {
                            placeBodyOverlays(session)
                        }.start()
                    }
                }
                val country = selectedCountry()
                if (country.isNotBlank()) requestRecipes(country, keepSelection = true)
                else refreshRecipeChoices(keepSelection = true)
                refreshOpenRecipeGridChrome()
                if (apiTokenMissing()) showMealIdleState()
                refreshTrend()
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
        binding.localeSuggestSwitch.setOnClickListener {
            val detected = deviceUiLang() ?: return@setOnClickListener
            acknowledgeLocaleSuggest(detected)
            val indexSwitch = langCodes.indexOf(detected).coerceAtLeast(0)
            AppLocale.applyUiLang(this, detected, explicit = true)
            binding.langSelect.setSelection(indexSwitch)
            applyLangChrome()
            Thread {
                runCatching { api.updatePreferredLang(detected) }
                val flags = flagsOrNull()
                runOnUiThread { applyFlagOptions(flags) }
                runCatching { refreshMealCalendar() }
                runCatching { loadLatestAdvice() }
            }.start()
            lastSessionJson?.let { session ->
                bindAdvice(session)
                bindOrganSessionUi(session)
                if (circlePanelZh.isNotBlank()) setCirclePanelText(circlePanelZh)
            }
            refreshTrend()
        }
        binding.localeSuggestKeep.setOnClickListener {
            acknowledgeLocaleSuggest(deviceUiLang())
            // Keep current UI lang as an explicit preference so tip stays dismissed.
            AppLocale.applyUiLang(this, currentLang(), explicit = true)
            hideLocaleSuggest()
        }
        maybeShowLocaleSuggest()
    }

    private fun setupRecipeSpinners() {
        bindSearch(binding.recipeCountry, emptyList(), prefix = true)
        bindSearch(binding.recipePick, emptyList(), revealAll = true)
        binding.recipeCountry.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                if (suppressCountryRecipeReload) return
                val name = s?.toString()?.trim().orEmpty()
                if (name.isEmpty()) {
                    (binding.recipeCountry.adapter as? ArrayAdapter<*>)?.filter?.filter("")
                }
                if (name == loadedCountry && name.isNotEmpty()) return
                if (name in countryNames) {
                    // Explicit user country pick: clear prior dish, reload, open grid.
                    cancelRecipeDebounce()
                    recipeNameSearchGen += 1
                    selectedRecipeId = -1
                    // Mark loading before clearing dish so the recipePick watcher does not
                    // drop the in-flight country list / loading status.
                    recipeListLoading = true
                    ensureRecipePickEditable()
                    binding.recipePick.setText("", false)
                    binding.recipePick.dismissDropDown()
                    requestRecipes(name, keepSelection = false, preserveTypedName = false, openGrid = true)
                } else {
                    // Country cleared / incomplete: drop dish + in-flight loads so an old
                    // country's selection cannot stick while the user retypes country.
                    cancelRecipeDebounce()
                    loadedCountry = ""
                    recipeListLoading = false
                    recipeLoadToken += 1
                    recipeNameSearchGen += 1
                    selectedRecipeId = -1
                    recipeRows = emptyList()
                    dismissRecipeGridDialog()
                    ensureRecipePickEditable()
                    binding.recipePick.dismissDropDown()
                    binding.recipePick.setText("", false)
                    bindSearch(binding.recipePick, emptyList(), revealAll = true)
                    if (!recipeEnsureBusy) {
                        binding.recipeDetailTop.text = ""
                        setRecipeStatus("")
                    }
                }
            }
        })
        binding.recipePick.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {
                synchronized(this@MainActivity) { recipeShowAllPasses = 0 }
            }
            override fun afterTextChanged(s: Editable?) {
                onRecipePickTextChanged(s?.toString().orEmpty())
            }
        })
        binding.recipeCountry.setOnFocusChangeListener { _, hasFocus ->
            if (hasFocus) showCountryMenu()
        }
        binding.recipeCountry.setOnClickListener { showCountryMenu() }
        binding.recipePick.setOnFocusChangeListener { _, hasFocus ->
            if (hasFocus) {
                revealRecipeList()
            } else {
                // Blur: never silent-create; hint「建立食譜」when not in list.
                maybeEnsureTypedRecipe(fromBlur = true)
            }
        }
        binding.recipePick.setOnClickListener { revealRecipeList() }
        binding.recipePick.setOnItemClickListener { _, _, position, _ ->
            val adapter = binding.recipePick.adapter ?: return@setOnItemClickListener
            val label = adapter.getItem(position)?.toString().orEmpty()
            if (label.isEmpty()) return@setOnItemClickListener
            applyRecipePickSelection(label)
        }
        binding.recipePick.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_SEARCH || actionId == EditorInfo.IME_ACTION_DONE) {
                maybeEnsureTypedRecipe(fromSubmit = true)
                true
            } else {
                false
            }
        }
        binding.recipeBodyAdvice.setOnCheckedChangeListener { _, _ ->
            refreshRecipeChoices(keepSelection = true)
        }
    }

    /** Keep recipe AutoCompleteTextView editable after country clear / adapter rebinds. */
    private fun ensureRecipePickEditable() {
        binding.recipePick.isEnabled = true
        binding.recipePick.isFocusable = true
        binding.recipePick.isFocusableInTouchMode = true
        binding.recipePick.isClickable = true
        binding.recipePick.isCursorVisible = true
    }

    /**
     * Programmatic country fill (recipe match / catalog correction).
     * Never opens the recipe grid — only explicit user country edits do.
     */
    private fun setRecipeCountryProgrammatically(country: String) {
        val name = country.trim()
        if (name.isEmpty()) return
        if (name !in countryNames) {
            countryNames = listOf(name) + countryNames
            bindSearch(binding.recipeCountry, countryNames, prefix = true)
        }
        suppressCountryRecipeReload = true
        try {
            loadedCountry = name
            if (binding.recipeCountry.text?.toString()?.trim() != name) {
                binding.recipeCountry.setText(name, false)
            }
        } finally {
            suppressCountryRecipeReload = false
        }
    }

    /** User picked a dropdown row (possibly `name（country）` from global search). */
    private fun applyRecipePickSelection(label: String) {
        val row = recipeRows.firstOrNull { recipeLabelWithCountry(it) == label }
            ?: recipeRows.firstOrNull { recipeLabel(it) == label }
            ?: findRecipeByTypedName(label)
        if (row == null) {
            showRecipeDetail(label)
            return
        }
        selectedRecipeId = row.optInt("id", -1)
        val country = row.optString("country").trim()
        val base = recipeLabel(row)
        // Dish pick may fill country — do not treat that as a country-select grid open.
        if (country.isNotEmpty() && selectedCountry().isEmpty()) {
            setRecipeCountryProgrammatically(country)
        }
        binding.recipePick.setText(base, false)
        showRecipeDetail(base)
    }

    private fun cancelRecipeDebounce() {
        recipeNameSearchRunnable?.let { recipeUiHandler.removeCallbacks(it) }
        recipeNameSearchRunnable = null
        recipeEnsureRunnable?.let { recipeUiHandler.removeCallbacks(it) }
        recipeEnsureRunnable = null
    }

    private fun onRecipePickTextChanged(raw: String) {
        val label = raw.trim()
        cancelRecipeDebounce()
        // Drop any in-flight empty-country name search before it can restore old text.
        recipeNameSearchGen += 1
        if (label.isEmpty()) {
            (binding.recipePick.adapter as? ArrayAdapter<*>)?.filter?.filter("")
            selectedRecipeId = -1
            // Empty dish is normal after country pick / list apply (setText("")).
            // Never wipe country recipeRows here — that raced with applyRecipeRowsToUi
            // (clearLoading then setText → watcher deleted the just-loaded Taiwan list
            // and the grid showed only「沒有符合的食譜」).
            if (!recipeListLoading && selectedCountry().isEmpty()) {
                recipeRows = emptyList()
                bindSearch(binding.recipePick, emptyList(), revealAll = true)
            }
            if (!recipeEnsureBusy && !recipeListLoading && selectedCountry().isEmpty()) {
                binding.recipeDetail.text = ""
            }
            return
        }
        val exact = findRecipeByTypedName(label)
        if (exact != null) {
            showRecipeDetail(recipeLabel(exact))
            return
        }
        if (recipeEnsureBusy) {
            showRecipeEnsuringStatus()
            return
        }
        val country = selectedCountry()
        if (country.isNotEmpty()) {
            // Country list is local — filter dropdown; never silent-create.
            (binding.recipePick.adapter as? ArrayAdapter<*>)?.filter?.filter(label) {
                if (binding.recipePick.isFocused) binding.recipePick.showDropDown()
            }
            if (recipeHasSubstringMatch(label)) {
                if (!isRecipeStatusMessage(binding.recipeDetail.text?.toString())) {
                    binding.recipeDetail.text = ""
                }
            } else {
                showRecipeCreateHint()
            }
        } else {
            // No country: API name search across Recipe.xls; create only via button.
            showRecipeSearchingStatus()
            scheduleRecipeNameSearch(label)
        }
    }

    private fun scheduleRecipeNameSearch(typed: String) {
        val plain = recipeNamePlain(typed)
        if (plain.isEmpty()) return
        val runnable = Runnable {
            Thread { loadRecipesByName(plain) }.start()
        }
        recipeNameSearchRunnable = runnable
        recipeUiHandler.postDelayed(runnable, 280)
    }

    private fun maybeEnsureTypedRecipe(fromBlur: Boolean = false, fromSubmit: Boolean = false) {
        val typed = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
        if (typed.isEmpty()) return
        if (findRecipeByTypedName(typed) != null) {
            showRecipeDetail(binding.recipePick.text?.toString().orEmpty())
            return
        }
        // Blur / IME done: never silent-create. Hint user to tap「建立食譜」.
        if (fromBlur || fromSubmit) {
            if (recipeHasSubstringMatch(typed)) {
                if (!isRecipeStatusMessage(binding.recipeDetail.text?.toString())) {
                    binding.recipeDetail.text = ""
                }
            } else {
                showRecipeCreateHint()
            }
        }
    }

    private fun showCountryMenu() {
        val adapter = binding.recipeCountry.adapter as? ArrayAdapter<*> ?: return
        val query = binding.recipeCountry.text?.toString()?.trim().orEmpty()
        if (query.isEmpty()) {
            adapter.filter.filter("") { binding.recipeCountry.showDropDown() }
        } else {
            binding.recipeCountry.showDropDown()
        }
    }

    private fun revealRecipeList() {
        val country = selectedCountry()
        // Country selected → multi-column grid popup (not a single-row dropdown).
        if (country.isNotBlank()) {
            if (recipeListLoading || recipeRows.isEmpty()) {
                if (recipeListLoading && loadedCountry == country) {
                    showRecipeListLoadingStatus(openGrid = true)
                    return
                }
                requestRecipes(country, keepSelection = true, preserveTypedName = true, openGrid = true)
                return
            }
            showRecipeGridDialog()
            return
        }
        if (recipeRows.isEmpty()) {
            // Allow focusing the dish field with no country — user can type to search.
            val typed = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
            if (typed.isNotEmpty()) scheduleRecipeNameSearch(typed)
            return
        }
        synchronized(this) { recipeShowAllPasses = 2 }
        binding.recipePick.requestFocus()
        (binding.recipePick.adapter as? ArrayAdapter<*>)?.filter?.filter("") {
            binding.recipePick.showDropDown()
        }
    }

    private fun dismissRecipeGridDialog() {
        recipeGridDialog?.dismiss()
        recipeGridDialog = null
        recipeGridRoot = null
        recipeGridFilterQuery = ""
    }

    /** Centered grid overlay: loading → sticky error → empty copy. */
    private fun recipeGridStatusText(): String {
        if (recipeListLoading) return recipeListLoadingMessage()
        val err = recipeGridErrorMessage?.trim().orEmpty()
        if (err.isNotEmpty()) return err
        return t("recipeGridEmpty")
    }

    private fun applyRecipeGridStatus(emptyView: TextView?, matchedEmpty: Boolean) {
        if (emptyView == null) return
        if (matchedEmpty) {
            emptyView.visibility = View.VISIBLE
            emptyView.text = recipeGridStatusText()
        } else {
            emptyView.visibility = View.GONE
        }
    }

    private fun showRecipeGridDialog() {
        val country = selectedCountry()
        if (country.isBlank()) return
        val existing = recipeGridDialog
        if (existing != null && existing.isShowing && recipeGridRoot != null) {
            // Country reload / reopen: reset category + filter for the full 餐點 list.
            recipeGridRoot?.findViewById<EditText>(R.id.recipeGridFilter)?.setText("")
            recipeGridRoot?.findViewById<Spinner>(R.id.recipeGridCategory)?.setSelection(0)
            recipeGridFilterQuery = ""
            refreshRecipeGridDialog()
            return
        }
        val view = layoutInflater.inflate(R.layout.dialog_recipe_grid, null)
        recipeGridRoot = view
        val titleView = view.findViewById<TextView>(R.id.recipeGridTitle)
        val closeBtn = view.findViewById<Button>(R.id.recipeGridClose)
        val filterInput = view.findViewById<EditText>(R.id.recipeGridFilter)
        val grid = view.findViewById<GridLayout>(R.id.recipeGrid)
        val emptyView = view.findViewById<TextView>(R.id.recipeGridEmpty)
        val missingHint = view.findViewById<TextView>(R.id.recipeGridMissingHint)
        val newName = view.findViewById<EditText>(R.id.recipeGridNewName)
        val categoryLabel = view.findViewById<TextView>(R.id.recipeGridCategoryLabel)
        val categorySpinner = view.findViewById<Spinner>(R.id.recipeGridCategory)
        val createBtn = view.findViewById<Button>(R.id.recipeGridCreate)
        titleView.text = t("recipeGridTitle").replace("{country}", country)
        closeBtn.text = t("recipeGridClose")
        filterInput.hint = t("recipeGridFilter")
        // Prefer loading copy immediately — dialog covers recipeDetail.
        emptyView.visibility = View.VISIBLE
        emptyView.text = recipeGridStatusText()
        missingHint.text = t("recipeGridMissingHint")
        newName.hint = t("recipeGridCreateName")
        categoryLabel?.text = t("recipeCatLabel")
        val catLabels = listOf(
            t("recipeCatStaple"),
            t("recipeCatDessert"),
            t("recipeCatDrink"),
        )
        val catValues = listOf("餐點", "點心", "飲料")
        categorySpinner?.adapter = ArrayAdapter(
            this,
            android.R.layout.simple_spinner_dropdown_item,
            catLabels,
        )
        categorySpinner?.setSelection(0)
        createBtn.text = t("recipeEnsure")
        val typed = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
        if (typed.isNotEmpty() && findRecipeByTypedName(typed) == null) {
            newName.setText(typed)
        }
        // Clear filter for country-wide list (empty input = show all rows).
        filterInput.setText("")
        recipeGridFilterQuery = ""
        val dialog = AlertDialog.Builder(this)
            .setView(view)
            .create()
        recipeGridDialog = dialog
        fun normalizePickerCat(raw: String): String {
            val text = raw.trim()
            return when {
                text in recipePickerCategories -> text
                text == "食品" || text == "主食" -> "餐點"
                text == "甜點" || text == "甜点" -> "點心"
                else -> "餐點"
            }
        }
        fun selectedPickerCat(): String {
            val idx = categorySpinner?.selectedItemPosition ?: 0
            return catValues.getOrNull(idx) ?: "餐點"
        }
        fun paintGrid() {
            val q = filterInput.text?.toString()?.trim().orEmpty()
            recipeGridFilterQuery = q
            val selectedCat = selectedPickerCat()
            val matched = recipeRows.filter { row ->
                normalizePickerCat(row.optString("category")) == selectedCat &&
                    (q.isEmpty() || recipeLabel(row).contains(q, ignoreCase = true))
            }
            grid.removeAllViews()
            grid.columnCount = 2
            matched.forEach { row ->
                val label = recipeLabel(row)
                val btn = Button(this).apply {
                    text = label
                    isAllCaps = false
                    textSize = 13f
                    minHeight = TypedValue.applyDimension(
                        TypedValue.COMPLEX_UNIT_DIP, 48f, resources.displayMetrics
                    ).toInt()
                    setOnClickListener {
                        applyRecipePickSelection(label)
                        dismissRecipeGridDialog()
                    }
                }
                val lp = GridLayout.LayoutParams().apply {
                    width = 0
                    height = ViewGroup.LayoutParams.WRAP_CONTENT
                    columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
                    setMargins(4, 4, 4, 4)
                }
                grid.addView(btn, lp)
            }
            applyRecipeGridStatus(emptyView, matched.isEmpty())
        }
        filterInput.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) { paintGrid() }
        })
        categorySpinner?.onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
            override fun onItemSelected(
                parent: android.widget.AdapterView<*>?,
                view: View?,
                position: Int,
                id: Long,
            ) {
                paintGrid()
            }
            override fun onNothingSelected(parent: android.widget.AdapterView<*>?) {}
        }
        closeBtn.setOnClickListener { dismissRecipeGridDialog() }
        createBtn.setOnClickListener {
            val name = recipeNamePlain(newName.text?.toString().orEmpty())
            if (name.isEmpty()) {
                Toast.makeText(this, "請先輸入要建立的食譜名稱", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            val catIdx = categorySpinner?.selectedItemPosition ?: 0
            pendingRecipeCategory = catValues.getOrNull(catIdx) ?: "餐點"
            binding.recipePick.setText(name, false)
            dismissRecipeGridDialog()
            Thread { ensureTypedRecipe() }.start()
        }
        dialog.setOnDismissListener {
            if (recipeGridDialog === dialog) {
                recipeGridDialog = null
                recipeGridRoot = null
            }
        }
        paintGrid()
        dialog.show()
        dialog.window?.setLayout(
            ViewGroup.LayoutParams.MATCH_PARENT,
            (resources.displayMetrics.heightPixels * 0.82).toInt()
        )
        // Re-paint after window layout so the centered overlay is visible immediately.
        refreshRecipeGridDialog()
    }

    private fun refreshRecipeGridDialog() {
        val root = recipeGridRoot ?: return
        val dialog = recipeGridDialog ?: return
        if (!dialog.isShowing && root.parent == null) return
        val grid = root.findViewById<GridLayout>(R.id.recipeGrid) ?: return
        val emptyView = root.findViewById<TextView>(R.id.recipeGridEmpty)
        val filterInput = root.findViewById<EditText>(R.id.recipeGridFilter)
        val titleView = root.findViewById<TextView>(R.id.recipeGridTitle)
        val country = selectedCountry()
        if (titleView != null && country.isNotEmpty()) {
            titleView.text = t("recipeGridTitle").replace("{country}", country)
        }
        // Prefer the live filter field; blank means show the full selected-category list.
        val q = filterInput?.text?.toString()?.trim().orEmpty()
        recipeGridFilterQuery = q
        val categorySpinner = root.findViewById<Spinner>(R.id.recipeGridCategory)
        val selectedCat = when (categorySpinner?.selectedItemPosition ?: 0) {
            1 -> "點心"
            2 -> "飲料"
            else -> "餐點"
        }
        fun normalizePickerCat(raw: String): String {
            val text = raw.trim()
            return when {
                text in recipePickerCategories -> text
                text == "食品" || text == "主食" -> "餐點"
                text == "甜點" || text == "甜点" -> "點心"
                else -> "餐點"
            }
        }
        val matched = recipeRows.filter { row ->
            normalizePickerCat(row.optString("category")) == selectedCat &&
                (q.isEmpty() || recipeLabel(row).contains(q, ignoreCase = true))
        }
        grid.removeAllViews()
        matched.forEach { row ->
            val label = recipeLabel(row)
            val btn = Button(this).apply {
                text = label
                isAllCaps = false
                textSize = 13f
                minHeight = TypedValue.applyDimension(
                    TypedValue.COMPLEX_UNIT_DIP, 48f, resources.displayMetrics
                ).toInt()
                setOnClickListener {
                    applyRecipePickSelection(label)
                    dismissRecipeGridDialog()
                }
            }
            val lp = GridLayout.LayoutParams().apply {
                width = 0
                height = ViewGroup.LayoutParams.WRAP_CONTENT
                columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
                setMargins(4, 4, 4, 4)
            }
            grid.addView(btn, lp)
        }
        applyRecipeGridStatus(emptyView, matched.isEmpty())
    }

    private fun recipeListLoadingMessage(): String = t("recipeListLoading")

    private fun showRecipeListLoadingStatus(openGrid: Boolean = false) {
        recipeListLoading = true
        recipeGridErrorMessage = null
        if (!recipeEnsureBusy) setRecipeStatus(recipeListLoadingMessage())
        // Show centered overlay in the picker while DB/API is in flight.
        if (openGrid || recipeGridDialog?.isShowing == true) {
            showRecipeGridDialog()
        } else {
            refreshRecipeGridDialog()
        }
    }

    private fun recipeCacheKey(countryName: String, byBody: Boolean): String {
        val scores = if (judgmentReady) lastScoresJson else ""
        val patterns = if (judgmentReady) lastPatternsJson else ""
        return listOf(
            countryName.trim(),
            currentLang(),
            if (byBody) "1" else "0",
            scores,
            patterns,
        ).joinToString("\u0001")
    }

    private fun recipeRowHasDetail(row: JSONObject): Boolean =
        row.optString("recipe").isNotBlank() ||
            row.optString("method").isNotBlank() ||
            row.optString("benefit").isNotBlank() ||
            row.has("nutrients")

    private fun bindSearch(
        field: AutoCompleteTextView,
        items: List<String>,
        prefix: Boolean = false,
        revealAll: Boolean = false
    ) {
        val source = items.toList()
        val adapter = object : ArrayAdapter<String>(
            this,
            android.R.layout.simple_dropdown_item_1line,
            ArrayList(source)
        ) {
            private val searchFilter = object : Filter() {
                override fun performFiltering(constraint: CharSequence?): FilterResults {
                    val forceAll = if (revealAll) {
                        synchronized(this@MainActivity) {
                            if (recipeShowAllPasses > 0) {
                                recipeShowAllPasses -= 1
                                true
                            } else {
                                false
                            }
                        }
                    } else {
                        false
                    }
                    val query = if (forceAll) "" else constraint?.toString()?.trim().orEmpty()
                    val matched = when {
                        query.isEmpty() -> source
                        prefix -> source.filter { it.startsWith(query, ignoreCase = true) }
                        else -> source.filter { it.contains(query, ignoreCase = true) }
                    }
                    return FilterResults().apply {
                        values = ArrayList(matched)
                        count = matched.size
                    }
                }

                override fun publishResults(constraint: CharSequence?, results: FilterResults?) {
                    clear()
                    @Suppress("UNCHECKED_CAST")
                    addAll((results?.values as? List<String>) ?: emptyList())
                    if (count > 0) notifyDataSetChanged() else notifyDataSetInvalidated()
                }
            }

            override fun getFilter(): Filter = searchFilter
        }
        field.setAdapter(adapter)
        // 0 = empty click / focus can open the full country or recipe list.
        field.threshold = 0
    }

    private fun selectedCountry(): String {
        val name = binding.recipeCountry.text?.toString()?.trim().orEmpty()
        return if (name in countryNames) name else ""
    }

    private fun rememberJudgment(json: JSONObject) {
        val scores = JSONObject()
        val patterns = JSONObject()
        val nestedScores = json.optJSONObject("scores")
        val nestedPatterns = json.optJSONObject("patterns")
        organPatterns.forEach { (patternKey, _) ->
            val scoreKey = patternKey.removeSuffix("_pattern") + "_score"
            val scoreValue = when {
                nestedScores != null && nestedScores.has(scoreKey) -> nestedScores.opt(scoreKey)
                json.has(scoreKey) -> json.opt(scoreKey)
                else -> null
            }
            // Only keep real 1–10 composites; 0 / blank = no source → shoot prompt in UI.
            val scoreInt = when (scoreValue) {
                null, JSONObject.NULL -> null
                is Number -> scoreValue.toInt()
                else -> scoreValue.toString().trim().toIntOrNull()
            }
            if (scoreInt != null && scoreInt in 1..10) {
                scores.put(scoreKey, scoreInt)
            }
            val patternValue = when {
                nestedPatterns != null && nestedPatterns.has(patternKey) -> nestedPatterns.optString(patternKey)
                json.has(patternKey) -> json.optString(patternKey)
                else -> ""
            }
            if (patternValue.isNotBlank()) patterns.put(patternKey, patternValue)
        }
        lastScoresJson = scores.toString()
        lastPatternsJson = patterns.toString()
        judgmentReady = scores.length() > 0 || patterns.length() > 0
    }

    private fun refreshSyndromeLegend() {
        bindSyndromeLegend(
            binding.bodyLegend,
            api::mediaUrl,
            http,
        ) { key -> t(key) }
    }

    private fun bindOrganSessionUi(json: JSONObject) {
        lastSessionJson = json
        rememberJudgment(json)
        // Prefer nested scores/patterns; records may also flatten organ_* columns.
        val nestedScores = json.optJSONObject("scores")
        val nestedPatterns = json.optJSONObject("patterns")
        val scores = JSONObject()
        val patterns = JSONObject()
        organPatterns.forEach { (patternKey, _) ->
            val scoreKey = patternKey.removeSuffix("_pattern") + "_score"
            val scoreValue = when {
                nestedScores != null && nestedScores.has(scoreKey) -> nestedScores.opt(scoreKey)
                json.has(scoreKey) -> json.opt(scoreKey)
                else -> null
            }
            // Only keep real 1–10 composites; 0 / blank = no source → shoot prompt in UI.
            val scoreInt = when (scoreValue) {
                null, JSONObject.NULL -> null
                is Number -> scoreValue.toInt()
                else -> scoreValue.toString().trim().toIntOrNull()
            }
            if (scoreInt != null && scoreInt in 1..10) {
                scores.put(scoreKey, scoreInt)
            }
            val patternValue = when {
                nestedPatterns != null && nestedPatterns.has(patternKey) -> nestedPatterns.optString(patternKey)
                json.has(patternKey) -> json.optString(patternKey)
                else -> ""
            }
            if (patternValue.isNotBlank()) patterns.put(patternKey, patternValue)
        }
        val shownScores = withoutMaleUterus(scores)
        val shownPatterns = withoutMaleUterus(patterns)
        val lang = currentLang()
        binding.organScoresHeading.text = t("organScoresHeading")
        binding.organScoresHeading.visibility = View.VISIBLE
        binding.organScores.visibility = View.VISIBLE
        bindOrganScores(
            binding.organScores,
            shownScores,
            shownPatterns,
            female,
            organLabel = { key -> UiLang.organName(lang, key) },
            organHealth = json.optJSONObject("organ_health"),
            lang = lang,
        )
        val summaryJson = JSONObject(json.toString())
        summaryJson.put("scores", shownScores ?: JSONObject())
        summaryJson.put("patterns", shownPatterns ?: JSONObject())
        val photoLines = photoJudgmentLines(summaryJson, female, showMst = isDesignerAccount())
            .filter { !isPlaceholderJudgmentLine(it) }
            .filter { line ->
                when {
                    line.startsWith("大便") -> hasPhotographedJudgment(summaryJson, "stool")
                    line.startsWith("尿尿") -> hasPhotographedJudgment(summaryJson, "urine")
                    line.startsWith("臉") || line.startsWith("唇") -> hasPhotographedJudgment(summaryJson, "face")
                    line.startsWith("舌") -> hasPhotographedJudgment(summaryJson, "tongue")
                    else -> true
                }
            }
        binding.sessionSummary.text = if (photoLines.isEmpty()) {
            t("sessionSummaryIdle")
        } else {
            photoLines.joinToString("\n") { line ->
                "・" + TcmI18n.localize(line, lang)
            }
        }
        // Completed photo judgments live only in the findings-style list (match website).
        if (!isTransientCircleStatus(circlePanelZh)) {
            binding.circleResult.text = ""
            binding.circleResult.visibility = View.GONE
        }
        bindFaceTongueDetailFolds(json)
    }

    /** Hidden detail sections (web 「細部說明」) for per-organ face / tongue lines. */
    private fun bindFaceTongueDetailFolds(json: JSONObject) {
        faceDetailZh = faceOrganDetailLines(json, female).joinToString("\n")
        tongueDetailZh = tongueOrganDetailLines(json, female).joinToString("\n")
        applyFaceTongueDetailVisibility()
    }

    private fun applyFaceTongueDetailVisibility() {
        val allow = canShowDetailExpand()
        if (!allow) {
            faceDetailExpanded = false
            tongueDetailExpanded = false
            binding.faceDetailToggle.visibility = View.GONE
            binding.faceDetailBody.visibility = View.GONE
            binding.tongueDetailToggle.visibility = View.GONE
            binding.tongueDetailBody.visibility = View.GONE
            return
        }
        val lang = currentLang()
        val faceLabel = t("faceDetailToggle")
        val tongueLabel = t("tongueDetailToggle")
        if (faceDetailZh.isBlank()) {
            binding.faceDetailToggle.visibility = View.GONE
            binding.faceDetailBody.visibility = View.GONE
        } else {
            binding.faceDetailToggle.visibility = View.VISIBLE
            binding.faceDetailToggle.text = if (faceDetailExpanded) "$faceLabel ▾" else "$faceLabel ▸"
            binding.faceDetailBody.text = TcmI18n.localize(faceDetailZh, lang)
            binding.faceDetailBody.visibility = if (faceDetailExpanded) View.VISIBLE else View.GONE
        }
        if (tongueDetailZh.isBlank()) {
            binding.tongueDetailToggle.visibility = View.GONE
            binding.tongueDetailBody.visibility = View.GONE
        } else {
            binding.tongueDetailToggle.visibility = View.VISIBLE
            binding.tongueDetailToggle.text = if (tongueDetailExpanded) "$tongueLabel ▾" else "$tongueLabel ▸"
            binding.tongueDetailBody.text = TcmI18n.localize(tongueDetailZh, lang)
            binding.tongueDetailBody.visibility = if (tongueDetailExpanded) View.VISIBLE else View.GONE
        }
    }

    private fun isTransientCircleStatus(text: String): Boolean {
        return text.contains("分析中") || text.contains("分析失敗") ||
            text.contains("analyzing", ignoreCase = true) ||
            text.contains("failed", ignoreCase = true) ||
            text.contains("タイムアウト") || text.contains("시간 초과")
    }

    private fun setCirclePanelText(zhText: String) {
        circlePanelZh = zhText
        if (!isTransientCircleStatus(zhText)) {
            // Completed photo judgments are listed in sessionSummary, matching website #findings.
            binding.circleResult.text = ""
            binding.circleResult.visibility = View.GONE
            return
        }
        val transientOnly = zhText.lineSequence()
            .map { it.trim() }
            .filter { it.isNotBlank() && isTransientCircleStatus(it) }
            .joinToString("\n")
        val shown = if (transientOnly.isBlank()) "" else TcmI18n.localize(transientOnly, currentLang())
        binding.circleResult.text = shown
        binding.circleResult.visibility = if (shown.isBlank()) View.GONE else View.VISIBLE
    }

    private fun bindAdvice(json: JSONObject) {
        lastSessionJson = json
        rememberJudgment(json)
        // Prefer explicit structured queries from advice.py; fall back to URL ?q=.
        // Google Search only: theme tokens + 特殊疾病 + 今日症狀（無則五臟六腑）.
        val dietArticle = SearchLinks.ensureIntentQuery(
            json.optString("diet_query")
                .ifBlank { SearchLinks.extractQuery(json.optString("diet_url")) },
            "食譜",
        )
        val dietVideo = SearchLinks.ensureIntentQuery(
            json.optString("diet_video_query")
                .ifBlank { SearchLinks.extractQuery(json.optString("diet_video_url")) }
                .ifBlank { dietArticle },
            "食譜",
            "影片",
        )
        val acuImage = SearchLinks.ensureIntentQuery(
            json.optString("acupoint_query")
                .ifBlank { SearchLinks.extractQuery(json.optString("acupoint_url")) },
            "穴道",
            "照片",
        )
        val acuVideo = SearchLinks.ensureIntentQuery(
            json.optString("acupoint_video_query")
                .ifBlank { SearchLinks.extractQuery(json.optString("acupoint_video_url")) }
                .ifBlank { acuImage },
            "穴道",
            "影片",
        )
        // Labels only — no raw URL strings in the UI.
        SearchLinks.bindLabeledLinks(
            binding.dietLink,
            listOf(
                t("dietLinkArticles") to dietArticle,
                t("dietLinkVideos") to dietVideo,
            ),
            this,
        )
        refreshAffiliateCarousel()
        SearchLinks.bindLabeledLinks(
            binding.acupointLink,
            listOf(
                t("acupointLinkImages") to acuImage,
                t("acupointLinkVideos") to acuVideo,
            ),
            this,
        )
    }

    private fun refreshAffiliateCarousel() {
        Thread {
            try {
                rememberServer()
                val diet = api.affiliates("diet").optJSONArray("affiliates") ?: JSONArray()
                val fitness = api.affiliates("fitness").optJSONArray("affiliates") ?: JSONArray()
                runOnUiThread {
                    renderAffiliateCarousel(
                        diet,
                        binding.affiliateCarouselLabel,
                        binding.affiliateCarouselScroll,
                        binding.affiliateCarouselTrack,
                        t("affiliateCarouselLabel"),
                        cardBg = "#F4FAF6",
                        titleColor = "#244834",
                        ctaColor = "#2F6F4E",
                    )
                    renderAffiliateCarousel(
                        fitness,
                        binding.fitnessAffiliateCarouselLabel,
                        binding.fitnessAffiliateCarouselScroll,
                        binding.fitnessAffiliateCarouselTrack,
                        t("fitnessAffiliateCarouselLabel"),
                        cardBg = "#F3F8FB",
                        titleColor = "#1F3F52",
                        ctaColor = "#2A6A8A",
                    )
                }
            } catch (_: Exception) {
                runOnUiThread {
                    renderAffiliateCarousel(
                        JSONArray(),
                        binding.affiliateCarouselLabel,
                        binding.affiliateCarouselScroll,
                        binding.affiliateCarouselTrack,
                        t("affiliateCarouselLabel"),
                    )
                    renderAffiliateCarousel(
                        JSONArray(),
                        binding.fitnessAffiliateCarouselLabel,
                        binding.fitnessAffiliateCarouselScroll,
                        binding.fitnessAffiliateCarouselTrack,
                        t("fitnessAffiliateCarouselLabel"),
                        cardBg = "#F3F8FB",
                        titleColor = "#1F3F52",
                        ctaColor = "#2A6A8A",
                    )
                }
            }
        }.start()
    }

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value.toFloat(),
            resources.displayMetrics,
        ).toInt()

    private fun renderAffiliateCarousel(
        rows: JSONArray,
        labelView: TextView,
        scrollView: View,
        track: LinearLayout,
        labelText: String,
        cardBg: String = "#F4FAF6",
        titleColor: String = "#244834",
        ctaColor: String = "#2F6F4E",
    ) {
        labelView.text = labelText
        track.removeAllViews()
        if (rows.length() == 0) {
            labelView.visibility = View.GONE
            scrollView.visibility = View.GONE
            return
        }
        for (i in 0 until rows.length()) {
            val item = rows.optJSONObject(i) ?: continue
            val go = item.optString("go_url").ifBlank {
                val slug = item.optString("slug")
                if (slug.isBlank()) "" else "/go/$slug"
            }
            if (go.isBlank()) continue
            val title = item.optString("title").ifBlank { item.optString("button_text") }.ifBlank { "健康推薦" }
            val platform = item.optString("platform_name")
            val cta = item.optString("button_text").ifBlank { "前往查看優惠" }
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(12), dp(10), dp(12), dp(10))
                setBackgroundColor(Color.parseColor(cardBg))
                minimumWidth = dp(168)
            }
            val titleView = TextView(this).apply {
                text = title
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(Color.parseColor(titleColor))
                textSize = 14f
            }
            card.addView(titleView)
            if (platform.isNotBlank()) {
                card.addView(
                    TextView(this).apply {
                        text = platform
                        setTextColor(Color.parseColor("#6D6256"))
                        textSize = 12f
                        setPadding(0, dp(2), 0, dp(6))
                    }
                )
            }
            card.addView(
                TextView(this).apply {
                    text = cta
                    setTextColor(Color.parseColor(ctaColor))
                    setTypeface(typeface, Typeface.BOLD)
                    textSize = 13f
                }
            )
            card.setOnClickListener { openAffiliateGo(go) }
            val lp = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ).apply { marginEnd = dp(10) }
            track.addView(card, lp)
        }
        val visible = track.childCount > 0
        labelView.visibility = if (visible) View.VISIBLE else View.GONE
        scrollView.visibility = if (visible) View.VISIBLE else View.GONE
    }

    private fun loadLatestAdvice() {
        try {
            rememberServer()
            val data = api.records()
            val records = data.optJSONArray("records") ?: return
            if (records.length() == 0) return
            // Prefer server today_judgment (same-day merge); else client-side merge.
            val latest = data.optJSONObject("today_judgment")
                ?: mergeSameDayJudgmentPayload(records)
                ?: return
            val feeling = sameDayFeelingFromRecords(data)
            runOnUiThread {
                // Prefill empty 今日感覺／不舒服 from same-day saved values (web parity).
                if (binding.symptoms.text.isNullOrBlank() && feeling.first.isNotBlank()) {
                    binding.symptoms.setText(feeling.first)
                }
                if (binding.discomfort.text.isNullOrBlank() && feeling.second.isNotBlank()) {
                    binding.discomfort.setText(feeling.second)
                }
                lastSessionJson = latest
                hydrateCircleResult(latest)
                bindAdvice(latest)
                bindOrganSessionUi(latest)
                binding.bodyImage.post {
                    Thread {
                        placeBodyOverlays(latest)
                    }.start()
                }
            }
        } catch (_: Exception) {
        }
    }

    /**
     * Newest-first fill of same-calendar-day modality fields for 今日檢測總結 / day panel.
     * Mirrors server [fetch_prior_session_context] merge so designer and normal accounts
     * see the same tongue / stool / urine statements after a later face-only shot.
     */
    private fun mergeSameDayJudgmentPayload(records: org.json.JSONArray): JSONObject? {
        if (records.length() == 0) return null
        val today = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US)
            .format(java.util.Date())
        val sameDay = mutableListOf<JSONObject>()
        for (i in 0 until records.length()) {
            val row = records.optJSONObject(i) ?: continue
            val day = row.optString("record_date", "").replace('T', ' ').take(10)
            if (day != today) break
            sameDay.add(row)
        }
        if (sameDay.isEmpty()) return null
        val merged = JSONObject(sameDay[0].toString())
        val region = merged.optJSONObject("region_colors") ?: JSONObject()
        fun fillColor(key: String) {
            if (region.optString(key).isBlank()) {
                val top = merged.optString(key).trim()
                if (top.isNotBlank()) region.put(key, top)
            }
        }
        for (key in listOf("face_color", "lip_color", "tongue_body_color", "tongue_coat_color")) {
            fillColor(key)
        }
        val health = merged.optJSONObject("organ_health") ?: JSONObject()
        val dm = health.optJSONObject("day_modalities") ?: JSONObject()
        val su = health.optJSONObject("stool_urine") ?: JSONObject()
        for (i in 1 until sameDay.size) {
            val row = sameDay[i]
            if (merged.optJSONObject("tongue_grid") == null && row.optJSONObject("tongue_grid") != null) {
                merged.put("tongue_grid", row.getJSONObject("tongue_grid"))
            }
            if (merged.optJSONObject("face_grid") == null && row.optJSONObject("face_grid") != null) {
                merged.put("face_grid", row.getJSONObject("face_grid"))
            }
            for (key in listOf("face_color", "lip_color", "tongue_body_color", "tongue_coat_color")) {
                if (merged.optString(key).isBlank()) {
                    val v = row.optString(key).trim()
                    if (v.isNotBlank()) {
                        merged.put(key, v)
                        region.put(key, v)
                    }
                }
                if (region.optString(key).isBlank()) {
                    val v = row.optString(key).trim()
                    if (v.isNotBlank()) region.put(key, v)
                }
            }
            val rowHealth = row.optJSONObject("organ_health")
            val rowDm = rowHealth?.optJSONObject("day_modalities")
            if (rowDm != null) {
                for (key in listOf("face", "tongue", "stool", "urine", "pulse")) {
                    if (!dm.has(key) && rowDm.optJSONObject(key) != null) {
                        dm.put(key, rowDm.getJSONObject(key))
                    }
                }
            }
            val rowSu = rowHealth?.optJSONObject("stool_urine")
            if (rowSu != null) {
                for (key in listOf("stool", "urine")) {
                    if (!su.has(key) && rowSu.optJSONObject(key) != null) {
                        su.put(key, rowSu.getJSONObject(key))
                    }
                }
                if (!su.has("findings") && rowSu.optJSONArray("findings") != null) {
                    su.put("findings", rowSu.getJSONArray("findings"))
                }
            }
            for (kind in listOf("stool", "urine")) {
                if (!merged.has(kind) && row.optJSONObject(kind) != null) {
                    merged.put(kind, row.getJSONObject(kind))
                }
            }
        }
        // Recover stool/urine notes nested only under day_modalities.
        for (kind in listOf("stool", "urine")) {
            if (!su.has(kind)) {
                val note = dm.optJSONObject(kind)?.optJSONObject("note")
                if (note != null) su.put(kind, note)
            }
            if (!merged.has(kind) && su.optJSONObject(kind) != null) {
                merged.put(kind, su.getJSONObject(kind))
            }
        }
        if (region.length() > 0) merged.put("region_colors", region)
        if (dm.length() > 0) health.put("day_modalities", dm)
        if (su.length() > 0) health.put("stool_urine", su)
        merged.put("organ_health", health)
        // Prefer face Lab MST from newest face_grid when present.
        if (!merged.has("mst") || merged.optInt("mst", 0) !in 1..10) {
            val lab = merged.optJSONObject("face_grid")
                ?.optJSONObject("complexion")
                ?.optJSONObject("lab")
            val mst = mstFromFaceLab(lab)
            if (mst != null) merged.put("mst", mst)
        }
        return merged
    }

    /** Nearest MST 1–10 from complexion Lab (mirrors app/mst.py; designer UI only). */
    private fun mstFromFaceLab(lab: JSONObject?): Int? {
        if (lab == null) return null
        val l = lab.optDouble("L", Double.NaN)
        val a = lab.optDouble("a", lab.optDouble("a_star", Double.NaN))
        val b = lab.optDouble("b", lab.optDouble("b_star", Double.NaN))
        if (!l.isFinite() || !a.isFinite() || !b.isFinite()) return null
        // Official MST Lab anchors (same table as app/mst.py).
        val anchors = arrayOf(
            doubleArrayOf(94.2, 1.5, 5.4),
            doubleArrayOf(92.3, 2.1, 7.3),
            doubleArrayOf(93.1, 0.2, 14.2),
            doubleArrayOf(87.6, 0.5, 17.8),
            doubleArrayOf(77.9, 3.5, 23.1),
            doubleArrayOf(55.1, 7.8, 26.7),
            doubleArrayOf(42.5, 12.3, 20.5),
            doubleArrayOf(30.7, 11.7, 13.3),
            doubleArrayOf(21.1, 2.7, 6.0),
            doubleArrayOf(14.6, 1.5, 3.5),
        )
        var bestId = 1
        var bestD = Double.POSITIVE_INFINITY
        for (i in anchors.indices) {
            val d = (l - anchors[i][0]).let { it * it } +
                (a - anchors[i][1]).let { it * it } +
                (b - anchors[i][2]).let { it * it }
            if (d < bestD) {
                bestD = d
                bestId = i + 1
            }
        }
        return bestId
    }

    /** Prefer API today_feeling; else first non-empty same-day symptoms/discomfort. */
    private fun sameDayFeelingFromRecords(data: org.json.JSONObject): Pair<String, String> {
        val fromApi = data.optJSONObject("today_feeling")
        if (fromApi != null) {
            val s = fromApi.optString("symptoms", "").trim()
            val d = fromApi.optString("discomfort", "").trim()
            if (s.isNotEmpty() || d.isNotEmpty()) return s to d
        }
        val records = data.optJSONArray("records") ?: return "" to ""
        var symptoms = ""
        var discomfort = ""
        val today = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US)
            .format(java.util.Date())
        for (i in 0 until records.length()) {
            val row = records.optJSONObject(i) ?: continue
            val day = row.optString("record_date", "").replace('T', ' ').take(10)
            if (day != today) break
            if (symptoms.isEmpty()) {
                val text = row.optString("symptoms", "").trim()
                if (text.isNotEmpty()) symptoms = text
            }
            if (discomfort.isEmpty()) {
                val text = row.optString("discomfort", "").trim()
                if (text.isNotEmpty()) discomfort = text
            }
            if (symptoms.isNotEmpty() && discomfort.isNotEmpty()) break
        }
        return symptoms to discomfort
    }

    /** Body-map stickers + side callouts with pattern text (心 · 實熱), same as web. */
    private fun placeBodyOverlays(json: JSONObject) {
        // Merge nested + flattened score/pattern columns (records often flatten).
        val nestedScores = json.optJSONObject("scores")
        val nestedPatterns = json.optJSONObject("patterns")
        val scores = JSONObject()
        val patterns = JSONObject()
        organPatterns.forEach { (patternKey, _) ->
            val scoreKey = patternKey.removeSuffix("_pattern") + "_score"
            val scoreValue = when {
                nestedScores != null && nestedScores.has(scoreKey) -> nestedScores.opt(scoreKey)
                json.has(scoreKey) -> json.opt(scoreKey)
                else -> null
            }
            val scoreInt = when (scoreValue) {
                null, JSONObject.NULL -> null
                is Number -> scoreValue.toInt()
                else -> scoreValue.toString().trim().toIntOrNull()
            }
            if (scoreInt != null && scoreInt in 1..10) {
                scores.put(scoreKey, scoreInt)
            }
            val patternValue = when {
                nestedPatterns != null && nestedPatterns.has(patternKey) ->
                    nestedPatterns.optString(patternKey)
                json.has(patternKey) -> json.optString(patternKey)
                else -> ""
            }
            if (patternValue.isNotBlank()) patterns.put(patternKey, patternValue)
        }
        applyBodyOverlays(
            binding.bodyMap,
            binding.bodyImage,
            json.optJSONObject("overlays"),
            scores,
            female,
            api::mediaUrl,
            http,
            patterns,
            currentLang(),
        )
    }

    private fun refreshRecipeChoices(keepSelection: Boolean = true) {
        val byBody = binding.recipeBodyAdvice.isChecked
        val country = binding.recipeCountry.text?.toString()?.trim().orEmpty()
        val keepId = if (keepSelection) selectedRecipeId else -1
        val scores = if (judgmentReady) lastScoresJson else ""
        val patterns = if (judgmentReady) lastPatternsJson else ""
        val lang = currentLang()
        val isFemale = female
        Thread {
            val names = fetchUsableCountries(byBody, scores, patterns, lang, isFemale, country) ?: return@Thread
            if (country.isNotBlank() && country in names) {
                val token = ++recipeLoadToken
                loadedCountry = country
                var typedSnapshot = ""
                val latch = java.util.concurrent.CountDownLatch(1)
                runOnUiThread {
                    typedSnapshot = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
                    latch.countDown()
                }
                latch.await(1, java.util.concurrent.TimeUnit.SECONDS)
                // Do not auto-ensure on language/body refresh — only preserve typed name if keep misses.
                loadRecipes(
                    country,
                    token,
                    keepId,
                    byBody,
                    typedSnapshot,
                    preserveTypedName = false
                )
            }
        }.start()
    }

    private fun fetchUsableCountries(
        byBody: Boolean,
        scores: String,
        patterns: String,
        lang: String,
        isFemale: Boolean,
        currentCountry: String
    ): List<String>? {
        return try {
            rememberServer()
            val data = api.recipeCountries(lang, scores, patterns, isFemale, byBody)
            val arr = data.optJSONArray("countries") ?: JSONArray()
            val names = ArrayList<String>(arr.length())
            for (i in 0 until arr.length()) {
                val name = arr.optString(i).trim()
                if (name.isNotEmpty()) names.add(name)
            }
            countryNames = names
            runOnUiThread {
                bindSearch(binding.recipeCountry, names, prefix = true)
                if (currentCountry.isNotEmpty() && currentCountry !in names) {
                    // Country list rebind dropped this value — clear quietly (no grid).
                    suppressCountryRecipeReload = true
                    try {
                        loadedCountry = ""
                        selectedRecipeId = -1
                        recipeRows = emptyList()
                        dismissRecipeGridDialog()
                        binding.recipeCountry.setText("", false)
                        binding.recipePick.setText("", false)
                        bindSearch(binding.recipePick, emptyList(), revealAll = true)
                        binding.recipeDetail.text = ""
                    } finally {
                        suppressCountryRecipeReload = false
                    }
                }
            }
            names
        } catch (e: Exception) {
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
            null
        }
    }

    /** Match server recipe_name_base: strip ★, trailing (tag), and ·/./． commentary. */
    private fun recipeNamePlain(label: String): String {
        var text = label.trim().replace(Regex("\\s*★\\s*$"), "").trim()
        for (i in 0 until 8) {
            val prev = text
            val paren = text.replace(Regex("[\\(（][^\\)）]*[\\)）]\\s*$"), "").trim()
            if (paren.isNotEmpty()) text = paren
            for (sep in listOf("·", ".", "．")) {
                val idx = text.indexOf(sep)
                if (idx <= 0) continue
                val base = text.substring(0, idx).trim()
                val rest = text.substring(idx + sep.length).trim()
                if (base.isEmpty() || rest.isEmpty()) continue
                if (
                    sep == "."
                    && Regex("^[vV]?\\d+$").matches(base)
                    && rest.firstOrNull()?.isDigit() == true
                ) {
                    continue
                }
                text = base
                break
            }
            if (text == prev) break
        }
        return text.replace("海顯", "海鮮")
    }

    private fun findRecipeByTypedName(typed: String): JSONObject? {
        val plain = recipeNamePlain(typed)
        if (plain.isEmpty()) return null
        return recipeRows.firstOrNull { recipeNamePlain(recipeLabel(it)).equals(plain, ignoreCase = true) }
            ?: recipeRows.firstOrNull { it.optString("name").trim().equals(plain, ignoreCase = true) }
    }

    private fun recipeIngredientCount(text: String): Int {
        return text.split("、")
            .map { it.trim() }
            .count { it.matches(Regex("^\\S.+\\s+\\d+(?:\\.\\d+)?\\s*克$")) }
    }

    /** True when any Recipe.xls fillable column is blank — must call /api/recipes/ensure. */
    private fun recipeNeedsColumnBackfill(row: JSONObject?): Boolean {
        if (row == null) return true
        val textKeys = listOf("recipe", "method", "benefit", "ban", "nutrient")
        if (textKeys.any { row.optString(it).trim().isEmpty() }) return true
        if (row.optString("country").trim().isEmpty()) return true
        if (row.has("has_nutrients") && !row.optBoolean("has_nutrients", true)) return true
        val nutrientKeys = listOf(
            "kcal", "fiber_g", "calcium_g", "iron_g", "zinc_g", "iodine_g", "selenium_g",
            "vitamin_b_g", "vitamin_c_g", "vitamin_d_g", "carb_g", "protein_g", "fat_g", "water_g"
        )
        if (nutrientKeys.any { !row.has(it) || row.isNull(it) }) return true
        if (recipeIngredientCount(row.optString("recipe")) < 3) return true
        return false
    }

    private fun recipeHasSubstringMatch(typed: String): Boolean {
        val q = recipeNamePlain(typed).lowercase()
        if (q.isEmpty()) return true
        return recipeRows.any { recipeLabel(it).contains(q, ignoreCase = true) }
    }

    private fun isRecipeStatusMessage(text: String?): Boolean {
        val value = text?.trim().orEmpty()
        if (value.isEmpty()) return false
        return value == t("搜尋中", "Searching", "検索中", "검색 중")
            || value == t("搜尋建檔中", "Searching and creating data", "検索してデータを作成中", "검색하며 데이터 작성 중")
            || value == t(
                "清單中沒有此食譜，請點「建立食譜」",
                "Not in list — tap Create recipe",
                "一覧にありません。「レシピを作成」を押してください",
                "목록에 없습니다. 레시피 만들기를 누르세요"
            )
            || value == recipeListLoadingMessage()
            || value.startsWith(t("建立食譜失敗", "Recipe ensure failed", "レシピ作成失敗", "레시피 작성 실패"))
    }

    private fun showRecipeSearchingStatus() {
        if (recipeEnsureBusy) {
            showRecipeEnsuringStatus()
            return
        }
        setRecipeStatus(t("搜尋中", "Searching", "検索中", "검색 중"))
    }

    private fun showRecipeCreateHint() {
        if (recipeEnsureBusy) {
            showRecipeEnsuringStatus()
            return
        }
        setRecipeStatus(
            t(
                "清單中沒有此食譜，請點「建立食譜」",
                "Not in list — tap Create recipe",
                "一覧にありません。「レシピを作成」を押してください",
                "목록에 없습니다. 레시피 만들기를 누르세요"
            )
        )
    }

    private fun showRecipeEnsuringStatus() {
        setRecipeStatus(
            t(
                "搜尋建檔中",
                "Searching and creating data",
                "検索してデータを作成中",
                "검색하며 데이터 작성 중"
            )
        )
    }

    private fun recipeLabelWithCountry(row: JSONObject): String {
        val base = recipeLabel(row)
        val country = row.optString("country").trim()
        val selected = selectedCountry()
        if (country.isEmpty() || (selected.isNotEmpty() && selected == country)) return base
        return "${recipeNamePlain(base)}（$country）"
    }

    private fun ensureTypedRecipe(quiet: Boolean = false) {
        val country = binding.recipeCountry.text?.toString()?.trim().orEmpty().let {
            if (it.isNotEmpty() && it in countryNames) it else it.ifBlank { "" }
        }
        val name = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
        if (name.isBlank()) {
            if (!quiet) {
                runOnUiThread {
                    Toast.makeText(this, "請先輸入要建立的食譜名稱", Toast.LENGTH_SHORT).show()
                }
            }
            return
        }
        if (country.isBlank() || country !in countryNames) {
            if (!quiet) {
                runOnUiThread {
                    Toast.makeText(this, t("recipePickCountryToCreate"), Toast.LENGTH_LONG).show()
                    binding.recipeCountry.requestFocus()
                    showCountryMenu()
                }
            }
            return
        }
        val existing = findRecipeByTypedName(name)
        // Full-column check — text-only rows (null kcal etc.) must still hit ensure
        // so schedule_recipe_column_backfill re-queues.
        val needsFill = recipeNeedsColumnBackfill(existing)
        val existingId = existing?.optInt("id", -1) ?: -1
        val alreadyQueued = existingId >= 0 && recipeBackfillQueuedIds.contains(existingId)
        if (existing != null && (!needsFill || alreadyQueued)) {
            runOnUiThread {
                selectedRecipeId = existingId
                val label = recipeLabel(existing)
                binding.recipePick.setText(label, false)
                showRecipeDetail(label)
            }
            return
        }
        val token = ++recipeEnsureToken
        recipeEnsureBusy = true
        try {
            rememberServer()
            runOnUiThread {
                cancelRecipeDebounce()
                // Keep the multilingual typed name visible while researching.
                binding.recipePick.setText(name, false)
                showRecipeEnsuringStatus()
                if (!quiet) Toast.makeText(this, "建立食譜中…", Toast.LENGTH_SHORT).show()
            }
            // Re-read country in case user filled it after ensure started.
            val ensureCountry = binding.recipeCountry.text?.toString()?.trim().orEmpty().let {
                when {
                    it.isNotEmpty() && it in countryNames -> it
                    it.isNotEmpty() -> it
                    else -> country
                }
            }
            val category = pendingRecipeCategory
            pendingRecipeCategory = null
            val data = api.ensureRecipe(ensureCountry, name, currentLang(), category)
            if (token != recipeEnsureToken) return
            runOnUiThread {
                if (token != recipeEnsureToken) return@runOnUiThread
                if (data.optBoolean("rejected", false)) {
                    val msg = data.optString("note").ifBlank {
                        t(
                            "目前僅支援中文／英文／日文／韓文食譜名稱",
                            "Only Chinese, English, Japanese, and Korean recipe names are supported",
                            "中・英・日・韓のレシピ名のみ対応しています",
                            "중·영·일·한 레시피 이름만 지원합니다"
                        )
                    }
                    binding.recipeDetail.text = msg
                    Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                val recipe = data.optJSONObject("recipe")
                val shown = recipe?.optString("name")?.ifBlank { name } ?: name
                val countryCorrected = data.optBoolean("country_corrected", false)
                if (countryCorrected) {
                    Toast.makeText(
                        this,
                        data.optString("note").ifBlank {
                            t(
                                "已依食譜庫找到此菜，並改回正確國家",
                                "Found in catalog; country corrected",
                                "カタログで見つけ、国を直しました",
                                "목록에서 찾아 국가를 고쳤습니다"
                            )
                        },
                        Toast.LENGTH_LONG
                    ).show()
                } else if (!quiet || data.optBoolean("created", false)) {
                    Toast.makeText(
                        this,
                        if (data.optBoolean("created", true)) "已寫入共用食譜庫：$shown（網站／App 同步）"
                        else "已更新／取得：$shown",
                        Toast.LENGTH_LONG
                    ).show()
                }
                if (recipe != null) {
                    val id = recipe.optInt("id", -1)
                    if (id >= 0) selectedRecipeId = id
                    if (id >= 0 && (
                            data.optBoolean("column_backfill_queued", false)
                                || data.optBoolean("created", false)
                                || data.optBoolean("updated", false)
                                || recipeNeedsColumnBackfill(recipe)
                            )
                    ) {
                        recipeBackfillQueuedIds.add(id)
                    }
                    // Prefer server localized name; fall back to the typed multilingual name.
                    val label = recipe.optString("name").ifBlank { name }.let { n ->
                        if (recipe.optBoolean("benefit_match")) "$n ★" else n
                    }
                    binding.recipePick.setText(label, false)
                    val resolvedCountry = recipe.optString("country").ifBlank {
                        binding.recipeCountry.text?.toString()?.trim().orEmpty()
                    }
                    if (resolvedCountry.isNotEmpty()) {
                        // Catalog may fill/correct country — never open the grid here.
                        setRecipeCountryProgrammatically(resolvedCountry)
                        // Wrong-country → catalog hit: reload list quietly (no grid popup).
                        if (countryCorrected) {
                            requestRecipes(
                                resolvedCountry,
                                keepSelection = true,
                                preserveTypedName = true,
                                openGrid = false,
                            )
                        }
                    }
                    // Merge created row into local list so detail can render immediately.
                    if (id < 0 || recipeRows.none { it.optInt("id", -1) == id }) {
                        recipeRows = listOf(recipe) + recipeRows
                    }
                    val labels = recipeRows.map {
                        if (selectedCountry().isEmpty()) recipeLabelWithCountry(it) else recipeLabel(it)
                    }
                    bindSearch(binding.recipePick, labels, revealAll = true)
                    showRecipeDetail(label)
                }
                if (!countryCorrected) refreshRecipeChoices(keepSelection = true)
            }
        } catch (e: Exception) {
            if (token != recipeEnsureToken) return
            runOnUiThread {
                binding.recipeDetail.text = e.message
                    ?: t("建立食譜失敗", "Recipe ensure failed", "レシピ作成失敗", "레시피 작성 실패")
                Toast.makeText(this, e.message, Toast.LENGTH_LONG).show()
            }
        } finally {
            if (token == recipeEnsureToken) {
                recipeEnsureBusy = false
                val followUp = recipeEnsureFollowUpName
                recipeEnsureFollowUpName = null
                if (!followUp.isNullOrBlank() && findRecipeByTypedName(followUp) == null) {
                    runOnUiThread {
                        binding.recipePick.setText(followUp, false)
                        Thread { ensureTypedRecipe(quiet = true) }.start()
                    }
                }
            }
        }
    }

    private fun requestRecipes(
        countryName: String,
        keepSelection: Boolean = false,
        preserveTypedName: Boolean = false,
        openGrid: Boolean = false
    ) {
        if (countryName.isBlank()) return
        val keepId = if (keepSelection) selectedRecipeId else -1
        val typedName = if (preserveTypedName || keepSelection) {
            recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
        } else {
            ""
        }
        if (!keepSelection && !preserveTypedName) {
            selectedRecipeId = -1
            // Country-change path: ensure the dish field is empty before reload.
            if (binding.recipePick.text?.isNotEmpty() == true) {
                binding.recipePick.setText("", false)
            }
        }
        val token = ++recipeLoadToken
        loadedCountry = countryName
        val byBody = binding.recipeBodyAdvice.isChecked
        val cacheKey = recipeCacheKey(countryName, byBody)
        val cached = synchronized(recipeCountryCache) { recipeCountryCache[cacheKey] }
        // Country-wide list: never carry a prior grid filter into the new country.
        recipeGridFilterQuery = ""
        binding.recipePick.dismissDropDown()
        if (cached != null && cached.isNotEmpty()) {
            // Instant paint from memory; still refresh in background.
            recipeRows = ArrayList(cached)
            ensureRecipePickEditable()
            bindSearch(binding.recipePick, cached.map { recipeLabel(it) }, revealAll = true)
            recipeListLoading = false
            applyCountryRecipeSelection(
                rows = cached,
                keepId = keepId,
                typedName = if (preserveTypedName || keepId >= 0) typedName else "",
                byBody = byBody,
            )
            if (openGrid) {
                showRecipeGridDialog()
            } else if (recipeGridDialog?.isShowing == true) {
                refreshRecipeGridDialog()
            }
        } else {
            recipeRows = emptyList()
            ensureRecipePickEditable()
            bindSearch(binding.recipePick, emptyList(), revealAll = true)
            // Open dialog first with centered 「讀取食譜資料庫」 before the network call.
            showRecipeListLoadingStatus(openGrid = openGrid)
        }
        Thread {
            loadRecipes(countryName, token, keepId, byBody, typedName, preserveTypedName, openGrid)
        }.start()
    }

    /** Fetch all pages for one fields mode (list or full). */
    private fun fetchRecipePages(
        countryName: String,
        token: Int,
        scores: String,
        patterns: String,
        byBody: Boolean,
        fields: String,
        pageSize: Int = 500,
    ): ArrayList<JSONObject> {
        val rows = ArrayList<JSONObject>()
        var offset = 0
        while (true) {
            if (token != recipeLoadToken) return rows
            val data = api.recipes(
                countryName, currentLang(), scores, patterns, female, byBody,
                limit = pageSize, offset = offset, fields = fields
            )
            if (token != recipeLoadToken) return rows
            val arr = data.optJSONArray("recipes") ?: JSONArray()
            for (i in 0 until arr.length()) {
                val row = arr.optJSONObject(i) ?: continue
                rows.add(row)
            }
            if (!data.optBoolean("has_more", false)) break
            val nextOffset = data.optInt("offset", offset) + arr.length()
            if (nextOffset <= offset || arr.length() == 0) break
            offset = nextOffset
        }
        return rows
    }

    private fun mergeRecipeRowsById(
        base: List<JSONObject>,
        richer: List<JSONObject>,
    ): ArrayList<JSONObject> {
        val byId = LinkedHashMap<Int, JSONObject>()
        for (row in base) {
            val id = row.optInt("id", -1)
            if (id >= 0) byId[id] = row
        }
        for (row in richer) {
            val id = row.optInt("id", -1)
            if (id >= 0) byId[id] = row
        }
        // Preserve list order from base when possible.
        val out = ArrayList<JSONObject>(byId.size)
        val seen = HashSet<Int>()
        for (row in base) {
            val id = row.optInt("id", -1)
            val merged = if (id >= 0) byId[id] else row
            if (merged != null) {
                out.add(merged)
                if (id >= 0) seen.add(id)
            }
        }
        for ((id, row) in byId) {
            if (id !in seen) out.add(row)
        }
        return out
    }

    private fun applyRecipeRowsToUi(
        countryName: String,
        token: Int,
        rows: List<JSONObject>,
        keepId: Int,
        typedName: String,
        preserveTypedName: Boolean,
        byBody: Boolean,
        openGrid: Boolean,
        clearLoading: Boolean,
    ) {
        if (token != recipeLoadToken) return
        if (selectedCountry() != countryName) return
        val labels = rows.map { recipeLabel(it) }
        recipeRows = ArrayList(rows)
        ensureRecipePickEditable()
        bindSearch(binding.recipePick, labels, revealAll = true)
        // Keep recipeListLoading true through dish-field updates so onRecipePickTextChanged
        // cannot wipe recipeRows, then clear and paint the grid.
        applyCountryRecipeSelection(
            rows = rows,
            keepId = keepId,
            typedName = if (preserveTypedName || keepId >= 0) typedName else "",
            byBody = byBody,
        )
        if (clearLoading) {
            recipeListLoading = false
            recipeGridErrorMessage = null
        }
        if (openGrid || recipeGridDialog?.isShowing == true) {
            showRecipeGridDialog()
        } else {
            refreshRecipeGridDialog()
        }
    }

    private fun loadRecipes(
        countryName: String,
        token: Int,
        keepId: Int,
        byBody: Boolean,
        typedName: String = "",
        preserveTypedName: Boolean = false,
        openGrid: Boolean = false
    ) {
        if (countryName.isBlank()) return
        try {
            rememberServer()
            val scores = if (judgmentReady) lastScoresJson else ""
            val patterns = if (judgmentReady) lastPatternsJson else ""
            // Phase 1: slim id/name list (~20× smaller) — grid paints immediately.
            val listRows = fetchRecipePages(
                countryName, token, scores, patterns, byBody, fields = "list"
            )
            if (token != recipeLoadToken) return
            runOnUiThread {
                applyRecipeRowsToUi(
                    countryName, token, listRows, keepId, typedName,
                    preserveTypedName, byBody, openGrid, clearLoading = true
                )
            }
            // Phase 2: full detail hydrate (server pick-cache makes this cheap).
            val fullRows = fetchRecipePages(
                countryName, token, scores, patterns, byBody, fields = "full"
            )
            if (token != recipeLoadToken) return
            val merged = mergeRecipeRowsById(listRows, fullRows)
            val cacheKey = recipeCacheKey(countryName, byBody)
            synchronized(recipeCountryCache) {
                recipeCountryCache[cacheKey] = ArrayList(merged)
            }
            runOnUiThread {
                applyRecipeRowsToUi(
                    countryName, token, merged, keepId, typedName,
                    preserveTypedName, byBody, openGrid, clearLoading = true
                )
                // Typed dish may only match after full hydrate.
                if (preserveTypedName && typedName.isNotEmpty() && selectedRecipeId < 0) {
                    applyCountryRecipeSelection(
                        rows = merged,
                        keepId = keepId,
                        typedName = typedName,
                        byBody = byBody,
                    )
                }
            }
        } catch (e: Exception) {
            runOnUiThread {
                if (token == recipeLoadToken) {
                    recipeListLoading = false
                    recipeGridErrorMessage = e.message?.trim().orEmpty().ifBlank {
                        t(
                            "讀取食譜失敗，請檢查伺服器位址後重試",
                            "Could not load recipes — check the server URL and retry",
                            "レシピの読み込みに失敗しました。サーバーURLを確認して再試行してください",
                            "레시피를 불러오지 못했습니다. 서버 주소를 확인한 뒤 다시 시도하세요"
                        )
                    }
                    if (openGrid || recipeGridDialog?.isShowing == true) {
                        showRecipeGridDialog()
                    } else {
                        refreshRecipeGridDialog()
                    }
                    if (!recipeEnsureBusy) {
                        setRecipeStatus(recipeGridErrorMessage ?: "")
                    }
                }
                Toast.makeText(this, e.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    /** Apply keep/typed selection after a country recipe page lands. */
    private fun applyCountryRecipeSelection(
        rows: List<JSONObject>,
        keepId: Int,
        typedName: String,
        byBody: Boolean,
    ) {
        val currentPlain = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
        val kept = if (keepId >= 0) rows.firstOrNull { it.optInt("id", -1) == keepId } else null
        val typedMatch = if (typedName.isNotEmpty()) {
            rows.firstOrNull { recipeNamePlain(recipeLabel(it)).equals(typedName, ignoreCase = true) }
                ?: rows.firstOrNull { it.optString("name").trim().equals(typedName, ignoreCase = true) }
        } else null
        val chosen = kept ?: typedMatch
        if (chosen != null) {
            val label = recipeLabel(chosen)
            if (!currentPlain.equals(recipeNamePlain(label), ignoreCase = true)) {
                binding.recipePick.setText(label, false)
            }
            showRecipeDetail(label)
            return
        }
        if (typedName.isNotEmpty()) {
            // Keep pending dish — never silently switch to first country recipe
            // and never silent-create; user taps「建立食譜」explicitly.
            selectedRecipeId = -1
            // Only rewrite when the field still matches the snapshot we loaded for;
            // never restore a stale typedName over newer edits / country-clear.
            if (currentPlain.equals(typedName, ignoreCase = true) || currentPlain.isEmpty()) {
                if (currentPlain.isEmpty()) binding.recipePick.setText(typedName, false)
            } else {
                // Stale typed snapshot — still clear loading status.
                if (!recipeEnsureBusy) setRecipeStatus("")
                return
            }
            if (!recipeEnsureBusy) showRecipeCreateHint()
            return
        }
        selectedRecipeId = -1
        if (currentPlain.isNotEmpty()) {
            // User typed while load ran with empty snapshot — leave their text.
            if (!recipeEnsureBusy) setRecipeStatus("")
        }
        // Do not setText("") when already empty — avoids a redundant TextWatcher pass.
        // Clear detail status; show empty-state copy only when the country list is truly empty.
        if (currentPlain.isEmpty() && !recipeEnsureBusy) {
            setRecipeStatus(
                if (rows.isEmpty()) {
                    if (byBody) {
                        t(
                            "沒有符合今日檢測與過敏條件的食譜。教學示範，非診斷。",
                            "No recipes pass today’s reading and allergy filters. Teaching demo, not a diagnosis.",
                            "今日の検出とアレルギー条件に合うレシピがありません。教材であり診断ではありません。",
                            "오늘 검사와 알레르기 조건에 맞는 레시피가 없습니다. 교육용이며 진단이 아닙니다."
                        )
                    } else {
                        t(
                            "沒有符合過敏條件的食譜。教學示範，非診斷。",
                            "No recipes pass the allergy filter. Teaching demo, not a diagnosis.",
                            "アレルギー条件に合うレシピがありません。教材であり診断ではありません。",
                            "알레르기 조건에 맞는 레시피가 없습니다. 교육용이며 진단이 아닙니다."
                        )
                    }
                } else ""
            )
        }
    }

    /** Cross-country dish search when no country is selected (web loadRecipesByName). */
    private fun loadRecipesByName(name: String) {
        val plain = recipeNamePlain(name)
        if (plain.isEmpty()) return
        val gen = ++recipeNameSearchGen
        val byBody = binding.recipeBodyAdvice.isChecked
        try {
            rememberServer()
            val scores = if (judgmentReady) lastScoresJson else ""
            val patterns = if (judgmentReady) lastPatternsJson else ""
            val pageSize = 40
            val rows = ArrayList<JSONObject>()
            val labels = ArrayList<String>()
            var offset = 0
            while (true) {
                if (gen != recipeNameSearchGen) return
                val data = api.recipes(
                    country = "",
                    lang = currentLang(),
                    scores = scores,
                    patterns = patterns,
                    female = female,
                    byBody = byBody,
                    name = plain,
                    limit = pageSize,
                    offset = offset,
                )
                if (gen != recipeNameSearchGen) return
                val arr = data.optJSONArray("recipes") ?: JSONArray()
                for (i in 0 until arr.length()) {
                    val row = arr.optJSONObject(i) ?: continue
                    rows.add(row)
                    labels.add(recipeLabelWithCountry(row))
                }
                if (!data.optBoolean("has_more", false)) break
                val nextOffset = data.optInt("offset", offset) + arr.length()
                if (nextOffset <= offset || arr.length() == 0) break
                offset = nextOffset
            }
            runOnUiThread {
                if (gen != recipeNameSearchGen) return@runOnUiThread
                // Country may have been filled while the name search was in flight.
                if (selectedCountry().isNotEmpty()) return@runOnUiThread
                // User cleared/retyped while this search was in flight — never restore old text.
                val current = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
                if (!current.equals(plain, ignoreCase = true)) return@runOnUiThread
                recipeRows = rows
                ensureRecipePickEditable()
                bindSearch(binding.recipePick, labels, revealAll = true)
                val exact = findRecipeByTypedName(plain)
                if (exact != null) {
                    selectedRecipeId = exact.optInt("id", -1)
                    // Fill country when a typed dish resolves (without opening the country grid).
                    val hitCountry = exact.optString("country").trim()
                    if (hitCountry.isNotEmpty() && selectedCountry().isEmpty()) {
                        setRecipeCountryProgrammatically(hitCountry)
                    }
                    showRecipeDetail(recipeLabel(exact))
                    if (rows.size > 1 && selectedCountry().isEmpty()) {
                        binding.recipePick.post {
                            synchronized(this@MainActivity) { recipeShowAllPasses = 2 }
                            binding.recipePick.showDropDown()
                        }
                    }
                    return@runOnUiThread
                }
                // Leave recipePick alone — setText(plain) fought delete/retype and stuck the field.
                if (rows.isNotEmpty()) {
                    if (!recipeEnsureBusy) binding.recipeDetail.text = ""
                    // No country yet: show name-search dropdown only (never the country grid).
                    binding.recipePick.post { revealRecipeList() }
                } else if (!recipeEnsureBusy) {
                    showRecipeCreateHint()
                }
            }
        } catch (e: Exception) {
            if (gen != recipeNameSearchGen) return
            runOnUiThread { Toast.makeText(this, e.message, Toast.LENGTH_LONG).show() }
        }
    }

    private fun recipeLocalizedName(row: JSONObject): String {
        val key = when (currentLang()) {
            "en" -> "name_en"
            "ja" -> "name_ja"
            "ko" -> "name_ko"
            else -> "name_zh"
        }
        return row.optString(key).ifBlank { row.optString("name") }
            .ifBlank { row.optString("name_zh") }
            .ifBlank { row.optString("name_en") }
            .ifBlank { row.optString("name_ja") }
            .ifBlank { row.optString("name_ko") }
            .trim()
    }

    private fun recipeLabel(row: JSONObject): String {
        val star = if (row.optBoolean("benefit_match")) " ★" else ""
        return recipeLocalizedName(row) + star
    }

    private fun refreshOpenRecipeGridChrome() {
        val root = recipeGridRoot ?: return
        val dialog = recipeGridDialog ?: return
        if (!dialog.isShowing) return
        val country = selectedCountry()
        root.findViewById<TextView>(R.id.recipeGridTitle)?.text =
            if (country.isNotBlank()) t("recipeGridTitle").replace("{country}", country)
            else t("recipeGridTitleGeneric")
        root.findViewById<Button>(R.id.recipeGridClose)?.text = t("recipeGridClose")
        root.findViewById<EditText>(R.id.recipeGridFilter)?.hint = t("recipeGridFilter")
        root.findViewById<TextView>(R.id.recipeGridMissingHint)?.text = t("recipeGridMissingHint")
        root.findViewById<EditText>(R.id.recipeGridNewName)?.hint = t("recipeGridCreateName")
        root.findViewById<TextView>(R.id.recipeGridCategoryLabel)?.text = t("recipeCatLabel")
        root.findViewById<Button>(R.id.recipeGridCreate)?.text = t("recipeEnsure")
        val spinner = root.findViewById<Spinner>(R.id.recipeGridCategory)
        val keep = spinner?.selectedItemPosition ?: 0
        val catLabels = listOf(
            t("recipeCatStaple"),
            t("recipeCatDessert"),
            t("recipeCatDrink"),
        )
        spinner?.adapter = ArrayAdapter(
            this,
            android.R.layout.simple_spinner_dropdown_item,
            catLabels,
        )
        spinner?.setSelection(keep.coerceIn(0, catLabels.lastIndex))
        refreshRecipeGridDialog()
    }

    private fun clearAffiliatePanels() {
        binding.recipeAffiliatePanel.removeAllViews()
        binding.recipeAffiliatePanel.visibility = View.GONE
        binding.foodAffiliatePanel.removeAllViews()
        binding.foodAffiliatePanel.visibility = View.GONE
    }

    private fun setRecipeStatus(text: String) {
        binding.recipeDetailTop.text = ""
        clearAffiliatePanels()
        binding.recipeDetail.text = text
    }

    private fun openAffiliateGo(goUrl: String) {
        val base = normalizeServerUrl(binding.server.text.toString()).ifBlank {
            prefs.getString("base_url", "") ?: ""
        }
        val path = goUrl.trim()
        if (path.isBlank()) return
        val absolute = when {
            path.startsWith("http://") || path.startsWith("https://") -> path
            base.isBlank() -> return
            path.startsWith("/") -> base.trimEnd('/') + path
            else -> base.trimEnd('/') + "/" + path
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(absolute)))
        } catch (_: Exception) {
            Toast.makeText(this, absolute, Toast.LENGTH_SHORT).show()
        }
    }

    private fun addAffiliateButton(panel: LinearLayout, label: String, goUrl: String) {
        val btn = Button(this)
        btn.text = label
        btn.isAllCaps = false
        btn.setOnClickListener { openAffiliateGo(goUrl) }
        panel.addView(
            btn,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        panel.visibility = View.VISIBLE
    }

    private fun renderAffiliatePanels(row: JSONObject) {
        clearAffiliatePanels()
        val aff = row.optJSONObject("affiliate")
        if (aff != null) {
            val go = aff.optString("go_url").ifBlank {
                val slug = aff.optString("slug")
                if (slug.isBlank()) "" else "/go/$slug"
            }
            if (go.isNotBlank()) {
                val heading = TextView(this)
                heading.text = t(
                    "懶人外食／體驗替代方案",
                    "Quick eats / experience alternatives",
                    "外食・体験の代替案",
                    "외식／체험 대안"
                )
                heading.setTypeface(heading.typeface, Typeface.BOLD)
                binding.recipeAffiliatePanel.addView(heading)
                addAffiliateButton(
                    binding.recipeAffiliatePanel,
                    t(
                        "沒時間自己煮？👉 預訂周邊健康蔬食餐廳（OpenTable / Klook 優惠餐券）",
                        "No time to cook? Book nearby healthy restaurants",
                        "自炊が面倒？近隣のヘルシー店を予約",
                        "요리할 시간 없나요? 근처 건강 식당 예약"
                    ),
                    go
                )
                addAffiliateButton(
                    binding.recipeAffiliatePanel,
                    t(
                        "想學更多道地料理？👉 報名健康烹飪體驗課（Viator / GetYourGuide）",
                        "Want more dishes? Book a cooking experience",
                        "もっと学びたい？料理体験を予約",
                        "더 배우고 싶나요? 요리 체험 신청"
                    ),
                    go
                )
                val btnText = aff.optString("button_text").ifBlank { "前往查看優惠" }
                val platform = aff.optString("platform_name")
                addAffiliateButton(
                    binding.recipeAffiliatePanel,
                    if (platform.isBlank()) btnText else "$btnText（$platform）",
                    go
                )
            }
        }
        val foods = row.optJSONArray("ingredient_affiliates") ?: JSONArray()
        var foodCount = 0
        for (i in 0 until foods.length()) {
            val item = foods.optJSONObject(i) ?: continue
            val foodAff = item.optJSONObject("affiliate")
            val slug = foodAff?.optString("slug")?.ifBlank { null }
                ?: item.optString("affiliate_slug").ifBlank { null }
                ?: continue
            val go = foodAff?.optString("go_url")?.ifBlank { null } ?: "/go/$slug"
            val name = item.optString("name").ifBlank { foodAff?.optString("title") ?: slug }
            val bits = mutableListOf<String>()
            if (item.has("kcal") && !item.isNull("kcal")) bits += "${Math.round(item.optDouble("kcal"))} kcal"
            if (item.has("protein_g") && !item.isNull("protein_g")) {
                bits += "蛋白 ${item.optDouble("protein_g")} g"
            }
            val meta = if (bits.isEmpty()) "" else " · " + bits.joinToString(" · ")
            val label = foodAff?.optString("button_text")?.ifBlank { null }
                ?: "🛒 購買推薦食材（iHerb / Amazon）"
            addAffiliateButton(binding.foodAffiliatePanel, "$name$meta\n$label", go)
            foodCount += 1
        }
        // Fallback: recipe-level affiliate also as a buy CTA under nutrients.
        if (foodCount == 0 && aff != null) {
            val go = aff.optString("go_url").ifBlank {
                val slug = aff.optString("slug")
                if (slug.isBlank()) "" else "/go/$slug"
            }
            if (go.isNotBlank()) {
                val btnText = aff.optString("button_text").ifBlank { "🛒 購買推薦食材（iHerb / Amazon）" }
                val title = aff.optString("title").ifBlank { "推薦食材" }
                addAffiliateButton(binding.foodAffiliatePanel, "$title\n$btnText", go)
            }
        }
    }

    private fun showRecipeDetail(label: String) {
        val plain = recipeNamePlain(label)
        val row = when {
            plain.isEmpty() -> null
            else -> findRecipeByTypedName(plain)
                ?: recipeRows.firstOrNull { recipeLabel(it) == label }
                ?: recipeRows.firstOrNull { recipeLabelWithCountry(it) == label }
        }
        if (row == null) {
            selectedRecipeId = -1
            // Keep ensuring/search status; never leave another dish's detail under this name.
            if (!recipeEnsureBusy && !isRecipeStatusMessage(binding.recipeDetail.text?.toString())) {
                binding.recipeDetailTop.text = ""
                binding.recipeDetail.text = ""
            }
            clearAffiliatePanels()
            return
        }
        selectedRecipeId = row.optInt("id", -1)
        if (!recipeRowHasDetail(row)) {
            // Slim list row — detail still hydrating; show status, keep selection.
            if (!recipeEnsureBusy) setRecipeStatus(recipeListLoadingMessage())
            clearAffiliatePanels()
            val country = selectedCountry()
            val byBody = binding.recipeBodyAdvice.isChecked
            if (country.isNotBlank()) {
                val token = recipeLoadToken
                val scoresSnap = if (judgmentReady) lastScoresJson else ""
                val patternsSnap = if (judgmentReady) lastPatternsJson else ""
                Thread {
                    try {
                        rememberServer()
                        val fullRows = fetchRecipePages(
                            country, token, scoresSnap, patternsSnap, byBody, fields = "full"
                        )
                        if (token != recipeLoadToken) return@Thread
                        val merged = mergeRecipeRowsById(recipeRows, fullRows)
                        synchronized(recipeCountryCache) {
                            recipeCountryCache[recipeCacheKey(country, byBody)] = ArrayList(merged)
                        }
                        runOnUiThread {
                            if (token != recipeLoadToken) return@runOnUiThread
                            recipeRows = merged
                            val labelNow = recipeNamePlain(binding.recipePick.text?.toString().orEmpty())
                            if (labelNow.isNotEmpty()) showRecipeDetail(labelNow)
                        }
                    } catch (_: Exception) {
                        // Keep loading/error status from the in-flight country load.
                    }
                }.start()
            }
            return
        }
        // Grid / free-text pick of incomplete row → ensure so backfill re-queues.
        val rid = selectedRecipeId
        if (
            recipeNeedsColumnBackfill(row)
            && rid >= 0
            && !recipeBackfillQueuedIds.contains(rid)
            && !recipeEnsureBusy
        ) {
            Thread { ensureTypedRecipe(quiet = true) }.start()
        }
        val recipe = t("食譜", "Recipe", "レシピ", "레시피")
        val method = t("煮法", "Method", "作り方", "조리법")
        val benefit = t("益處", "Benefits", "益処", "유익")
        val ban = t("禁忌", "Contraindications", "禁忌", "금기")
        val nutrient = t("元素", "Nutrients", "栄養素", "영양소")
        val allergens = t("過敏原", "Allergens", "アレルゲン", "알레르기 유발 물질")
        val top = listOf(
            recipe to row.optString("recipe"),
            method to row.optString("method")
        ).filter { it.second.isNotBlank() }
            .joinToString("\n\n") { it.first + "\n" + it.second }
        // Prefer nutrients object so names/units follow UI lang (API nutrient_line is zh-only).
        val nutrientSummary = UiLang.formatNutrientSummaryLine(this, row.optJSONObject("nutrients"))
            .ifBlank { row.optString("nutrient_line") }
        val bottomParts = mutableListOf<String>()
        listOf(
            benefit to row.optString("benefit"),
            ban to row.optString("ban"),
            nutrient to row.optString("nutrient"),
            allergens to row.optString("allergens")
        ).filter { it.second.isNotBlank() }
            .forEach { bottomParts.add(it.first + "\n" + it.second) }
        if (nutrientSummary.isNotBlank()) bottomParts.add(nutrientSummary)
        bottomParts.add(
            t("教學示範，非診斷。", "Teaching demo, not a diagnosis.", "教材デモであり診断ではありません。", "교육 시연이며 진단이 아닙니다.")
        )
        binding.recipeDetailTop.text = top
        binding.recipeDetail.text = bottomParts.joinToString("\n\n")
        renderAffiliatePanels(row)
    }

    private fun withoutMaleUterus(source: JSONObject?): JSONObject? {
        if (female || source == null) return source
        val copy = JSONObject()
        val keys = source.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (key == "uterus" || key.startsWith("uterus_")) continue
            copy.put(key, source.get(key))
        }
        return copy
    }

    private fun healthyPatterns(scores: JSONObject?, patterns: JSONObject?): String {
        if (patterns == null) return ""
        val copy = JSONObject(patterns.toString())
        val keys = copy.keys()
        while (keys.hasNext()) {
            val patternKey = keys.next()
            if (!patternKey.endsWith("_pattern")) continue
            val scoreKey = patternKey.removeSuffix("_pattern") + "_score"
            val score = scores?.optInt(scoreKey, -1) ?: -1
            if (score >= 8) copy.put(patternKey, "健康")
        }
        return copy.toString()
    }

    private fun withoutMaleUterusText(text: String): String {
        if (female || !text.contains("子宮")) return text
        val kept = StringBuilder()
        val buf = StringBuilder()
        for (ch in text) {
            buf.append(ch)
            if (ch == '。' || ch == '；' || ch == '\n') {
                val sentence = buf.toString()
                if (!sentence.contains("子宮")) kept.append(sentence)
                buf.clear()
            }
        }
        if (buf.isNotEmpty() && !buf.contains("子宮")) kept.append(buf)
        return kept.toString().trim()
    }

    /** True when local 寸關尺 JSON or server day session already includes pulse. */
    private fun hasPulseMeasurement(json: JSONObject): Boolean {
        if (pulseReady(pulseJson)) return true
        val keys = json.optJSONObject("organ_health")?.optJSONArray("source_keys")
        if (keys != null) {
            for (i in 0 until keys.length()) {
                if (keys.optString(i) == "pulse") return true
            }
        }
        val pulse = json.optJSONObject("organ_health")
            ?.optJSONObject("day_modalities")
            ?.optJSONObject("pulse")
        if (pulse != null &&
            (pulse.optBoolean("present") ||
                pulse.optJSONArray("findings") != null ||
                pulse.optString("color_label").isNotBlank())
        ) {
            return true
        }
        return false
    }

    /** Readable 五臟六腑 status from measured scores/patterns (not raw JSON dump). */
    private fun formatOrganStatusLines(scores: JSONObject?, patterns: JSONObject?): Pair<String, String> {
        val scoreBits = mutableListOf<String>()
        val patternBits = mutableListOf<String>()
        ORGAN_SCORE_META.forEach { meta ->
            if (meta.femaleOnly && !female) return@forEach
            val score = scores?.optInt(meta.scoreKey, -1)?.takeIf { it >= 0 }
            val rawPattern = patterns?.optString(meta.patternKey).orEmpty()
            val lang = currentLang()
            val label = patternDisplayLabel(score, rawPattern, lang)
            val name = UiLang.organName(lang, meta.key)
            if (score != null) scoreBits.add("$name$score")
            if (label.isNotBlank()) patternBits.add("$name$label")
        }
        return scoreBits.joinToString("、") to patternBits.joinToString("、")
    }

    private fun pretty(json: JSONObject): String {
        val scores = json.optJSONObject("scores")
        val patterns = json.optJSONObject("patterns")
        rememberJudgment(json)
        val shownScores = withoutMaleUterus(scores)
        val shownPatterns = withoutMaleUterus(patterns)
        // Do not paste raw search URLs here — clickable labels live in dietLink / acupointLink.
        // Hide diet_advice prose (食療整理／建議參考／教學參考非診斷); keep link hint only.
        val parts = mutableListOf(
            "匿名紀錄已寫入 MySQL（教學參考，非診斷）",
            t("dietLinkHint"),
        )
        // Under 連結搜尋: hide 脈診分數／證型 until 寸關尺 has measured data.
        if (hasPulseMeasurement(json)) {
            val organSummary = try {
                org.json.JSONObject(pulseJson ?: "{}").optString("organ_summary").trim()
            } catch (_: Exception) {
                ""
            }
            val patternForDisplay = try {
                val hp = healthyPatterns(shownScores, shownPatterns)
                if (hp.isNotBlank()) JSONObject(hp) else shownPatterns
            } catch (_: Exception) {
                shownPatterns
            }
            val (scoreLine, patternLine) = formatOrganStatusLines(shownScores, patternForDisplay)
            if (organSummary.isNotBlank()) {
                parts.add("脈診分數：\n$organSummary")
            } else if (scoreLine.isNotBlank()) {
                parts.add("脈診分數：$scoreLine")
            }
            if (patternLine.isNotBlank()) {
                parts.add("證型：$patternLine")
            }
        }
        return parts.joinToString("\n")
    }
}

