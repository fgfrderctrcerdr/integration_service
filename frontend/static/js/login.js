// Login page. Public registration is disabled — only the login form is wired
// up. If the server says `must_change_password`, we open the in-page modal and
// drive the change-password flow there.

document.addEventListener("DOMContentLoaded", () => {
    // If a session cookie still works, the dashboard will load; otherwise the
    // dashboard's own auth check redirects back here.
    fetch("/api/auth/me", { credentials: "include" })
        .then((r) => r.ok ? r.json() : null)
        .then((data) => {
            if (data && data.authenticated && data.username) {
                AppSec.setCurrentUsername(data.username);
                window.location.href = data.is_admin ? "/admin" : "/dashboard";
            }
        })
        .catch(() => {});

    const loginForm = document.getElementById("login-form");
    const loginError = document.getElementById("login-error");

    function showLoginError(message) {
        loginError.textContent = message;
        loginError.classList.remove("hidden");
    }

    // ===== Force-change-password modal =====
    const fcModal = document.getElementById("force-change-modal");
    const fcCurrent = document.getElementById("fc-current");
    const fcNew = document.getElementById("fc-new");
    const fcConfirm = document.getElementById("fc-confirm");
    const fcError = document.getElementById("fc-error");
    const fcSubmit = document.getElementById("fc-submit");

    let pendingChangeToken = null;

    function showFcError(msg) {
        fcError.textContent = msg;
        fcError.classList.remove("hidden");
    }

    function clearFcError() {
        fcError.textContent = "";
        fcError.classList.add("hidden");
    }

    function openForceChangeModal(changeToken, prefillCurrent) {
        pendingChangeToken = changeToken;
        fcCurrent.value = prefillCurrent || "";
        fcNew.value = "";
        fcConfirm.value = "";
        clearFcError();
        fcModal.classList.remove("hidden");
        fcNew.focus();
    }

    function closeForceChangeModal() {
        fcModal.classList.add("hidden");
        pendingChangeToken = null;
    }

    fcSubmit.addEventListener("click", async () => {
        clearFcError();

        const currentPassword = fcCurrent.value;
        const newPassword = fcNew.value;
        const confirmPassword = fcConfirm.value;

        if (!currentPassword || !newPassword || !confirmPassword) {
            showFcError("Все поля обязательны");
            return;
        }
        if (newPassword.length < 8) {
            showFcError("Новый пароль должен быть не менее 8 символов");
            return;
        }
        if (newPassword !== confirmPassword) {
            showFcError("Новые пароли не совпадают");
            return;
        }
        if (newPassword === currentPassword) {
            showFcError("Новый пароль должен отличаться от старого");
            return;
        }

        try {
            const response = await fetch("/api/auth/change-password", {
                method: "POST",
                credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    current_password: currentPassword,
                    new_password: newPassword,
                    confirm_password: confirmPassword,
                    change_token: pendingChangeToken,
                }),
            });
            const data = await response.json();
            if (data.success) {
                AppSec.setCurrentUsername(data.username);
                closeForceChangeModal();
                window.location.href = data.is_admin ? "/admin" : "/dashboard";
            } else {
                showFcError(data.error || "Ошибка смены пароля");
            }
        } catch (_e) {
            showFcError("Ошибка соединения с сервером");
        }
    });

    // ===== Login form =====
    loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        loginError.classList.add("hidden");

        const username = document.getElementById("login-username").value.trim();
        const password = document.getElementById("login-password").value;

        if (!username || !password) {
            showLoginError("Пожалуйста, заполните все поля");
            return;
        }

        try {
            const response = await fetch("/api/login", {
                method: "POST",
                credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username, password }),
            });
            const data = await response.json();

            if (response.ok && data.success && data.must_change_password) {
                // Open the modal pre-filled with the temporary password the
                // user just typed. They only have to set the new one.
                openForceChangeModal(data.change_token, password);
                return;
            }

            if (data.success) {
                AppSec.setCurrentUsername(data.username || username);
                window.location.href = data.is_admin ? "/admin" : "/dashboard";
            } else {
                showLoginError(data.error || "Неверный логин или пароль");
            }
        } catch (_e) {
            showLoginError("Ошибка соединения с сервером");
        }
    });
});
