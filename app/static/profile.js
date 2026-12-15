const profileMsg = document.getElementById("profile-msg");
const changePasswordMsg = document.getElementById("change-password-msg");
fillHealthFlags(document, {});

async function loadProfile() {
  const data = await api("/api/me?include_email=true");
  if (!data.logged_in) {
    window.location.href = "/";
    return;
  }
  const user = data.user;
  window.__healthingUser = user || {};
  applyPreferredLangFromUser(user);
  // Reload flags for preferred lang so allergen/disease labels match the UI.
  await loadHealthFlagOptions(getUiLang());
  document.getElementById("anon-id").textContent = user.user_id;
  document.getElementById("email").value = user.email || "";
  document.getElementById("nickname").value = user.nickname || "";
  document.getElementById("birth_year").value = user.birth_year || "";
  document.getElementById("gender").value = user.gender || "";
  document.getElementById("height").value = user.height ?? "";
  document.getElementById("weight").value = user.weight ?? "";
  fillHealthFlags(document, user);
  if (typeof updateProfileBmi === "function") updateProfileBmi();
  applyUiLangChrome();
}

document.getElementById("profile-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  profileMsg.textContent = "";
  try {
    await api("/api/profile", {
      method: "POST",
      body: formBody({
        nickname: document.getElementById("nickname").value,
        birth_year: document.getElementById("birth_year").value,
        gender: document.getElementById("gender").value,
        height: document.getElementById("height").value,
        weight: document.getElementById("weight").value,
        preferred_lang: getUiLang(),
        ...selectedHealthFlags(document),
      }),
    });
    profileMsg.textContent = uiText("saved");
    profileMsg.className = "status ok";
    window.location.href = "/";
  } catch (err) {
    profileMsg.textContent = formatApiError(err);
    profileMsg.className = "status err";
  }
});

document.getElementById("change-password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  changePasswordMsg.textContent = "";
  changePasswordMsg.className = "status";
  const currentPassword = document.getElementById("current_password").value;
  const newPassword = document.getElementById("new_password").value;
  const newPasswordConfirm = document.getElementById("new_password_confirm").value;
  if (!currentPassword) {
    changePasswordMsg.textContent = uiText("changePasswordNeedCurrent");
    changePasswordMsg.className = "status err";
    return;
  }
  if (newPassword.length < 6) {
    changePasswordMsg.textContent = uiText("passwordMinHint");
    changePasswordMsg.className = "status err";
    return;
  }
  if (newPassword !== newPasswordConfirm) {
    changePasswordMsg.textContent = uiText("changePasswordMismatch");
    changePasswordMsg.className = "status err";
    return;
  }
  if (newPassword === currentPassword) {
    changePasswordMsg.textContent = uiText("changePasswordSame");
    changePasswordMsg.className = "status err";
    return;
  }
  if (!window.confirm(uiText("changePasswordConfirm"))) {
    return;
  }
  try {
    await api("/api/change-password", {
      method: "POST",
      body: formBody({
        current_password: currentPassword,
        new_password: newPassword,
        new_password_confirm: newPasswordConfirm,
      }),
    });
    document.getElementById("current_password").value = "";
    document.getElementById("new_password").value = "";
    document.getElementById("new_password_confirm").value = "";
    changePasswordMsg.textContent = uiText("changePasswordOk");
    changePasswordMsg.className = "status ok";
  } catch (err) {
    changePasswordMsg.textContent = formatApiError(err);
    changePasswordMsg.className = "status err";
  }
});

const updateProfileBmi = bindBmiInputs(
  document.getElementById("height"),
  document.getElementById("weight"),
  document.getElementById("bmi-live"),
);

bindUiLang();
loadHealthFlagOptions()
  .then(() => fillHealthFlags(document, {}))
  .then(() => loadProfile())
  .catch((err) => {
    profileMsg.textContent = formatApiError(err);
    profileMsg.className = "status err";
  });
