package com.tube.healthing

/**
 * Durable designer-only UI gate (HIRE-108).
 *
 * Only [DESIGNER_EMAIL] may see 臉色/舌頭細部說明 and 寸關尺脈診.
 * Gate on auth token + email only — never on debug/build flavor alone
 * (side-branch APK overlays previously showed teaching UI to every account).
 */
object DesignerAccess {
    const val DESIGNER_EMAIL = "cowin.parts@gmail.com"
    const val PREF_LOGGED_IN_EMAIL = "logged_in_email"

    fun normalizeEmail(raw: String?): String = raw?.trim()?.lowercase().orEmpty()

    fun isDesignerEmail(email: String?): Boolean =
        normalizeEmail(email) == DESIGNER_EMAIL

    /** Designer teaching UI after auth: bearer token + exact email. */
    fun canShowDesignerUi(hasAuthToken: Boolean, email: String?): Boolean =
        hasAuthToken && isDesignerEmail(email)
}
