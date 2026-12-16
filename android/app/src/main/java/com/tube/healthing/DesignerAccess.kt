package com.tube.healthing

/**
 * Durable designer-only UI gate (HIRE-108).
 *
 * Only [DESIGNER_EMAIL] may see 臉色/舌頭細部說明 (and teaching grids on web).
 * 寸關尺脈診 additionally requires a debug/test build (release always hides).
 *
 * Gate on auth token + exact email — never unlock on a debug-build flag alone
 * (side-branch APK overlays previously showed teaching UI to every account).
 *
 * Callers must re-apply after login/register/account switch (not only cold start),
 * and must set the login-form email immediately after auth before any UI bind.
 */
object DesignerAccess {
    const val DESIGNER_EMAIL = "cowin.parts@gmail.com"
    const val PREF_LOGGED_IN_EMAIL = "logged_in_email"

    fun normalizeEmail(raw: String?): String {
        val email = raw?.trim()?.lowercase().orEmpty()
        if (email.isBlank() || email == "null" || '@' !in email) return ""
        return email
    }

    fun isDesignerEmail(email: String?): Boolean =
        normalizeEmail(email) == DESIGNER_EMAIL

    /** Designer teaching UI after auth: bearer token + exact email. */
    fun canShowDesignerUi(hasAuthToken: Boolean, email: String?): Boolean =
        hasAuthToken && isDesignerEmail(email)

    /**
     * 寸關尺 entry: debug/test builds + designer email only.
     * Release/production builds always hide.
     */
    fun canShowPulseUi(isDebugBuild: Boolean, hasAuthToken: Boolean, email: String?): Boolean =
        isDebugBuild && canShowDesignerUi(hasAuthToken, email)
}
