// Admin panel: list users + create new ones with a temporary password.

document.addEventListener("DOMContentLoaded", async () => {
    // Verify admin access via /api/auth/me before doing anything else.
    let me;
    try {
        const r = await AppSec.apiFetch("/api/auth/me");
        me = r.ok ? await r.json() : null;
    } catch (_e) {
        me = null;
    }
    if (!me || !me.authenticated) {
        window.location.href = "/";
        return;
    }
    if (!me.is_admin) {
        window.location.href = "/dashboard";
        return;
    }
    AppSec.setCurrentUsername(me.username);

    const tbody = document.getElementById("users-tbody");
    const form = document.getElementById("create-user-form");
    const cuError = document.getElementById("cu-error");
    const cuSuccess = document.getElementById("cu-success");

    function showCreateError(msg) {
        cuSuccess.classList.add("hidden");
        cuError.textContent = msg;
        cuError.classList.remove("hidden");
    }
    function showCreateSuccess(msg) {
        cuError.classList.add("hidden");
        cuSuccess.textContent = msg;
        cuSuccess.classList.remove("hidden");
    }

    // ===== UI-модалки (замена нативных alert/confirm/prompt) =====
    function _uiOverlay() {
        const ov = document.createElement("div");
        ov.className = "fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center p-4";
        return ov;
    }
    function uiAlert(message, isError = false) {
        return new Promise((resolve) => {
            const ov = _uiOverlay();
            const btn = isError ? "bg-red-600 hover:bg-red-700" : "bg-indigo-600 hover:bg-indigo-700";
            ov.innerHTML = `<div class="bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full">
                <p class="text-gray-700 mb-6 whitespace-pre-line">${AppSec.escapeHtml(String(message))}</p>
                <div class="text-right"><button class="px-6 py-2 ${btn} text-white rounded-lg font-semibold">OK</button></div></div>`;
            document.body.appendChild(ov);
            const done = () => { ov.remove(); resolve(); };
            ov.querySelector("button").onclick = done;
            ov.onclick = (e) => { if (e.target === ov) done(); };
        });
    }
    function uiConfirm(message) {
        return new Promise((resolve) => {
            const ov = _uiOverlay();
            ov.innerHTML = `<div class="bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full">
                <p class="text-gray-700 mb-6 whitespace-pre-line">${AppSec.escapeHtml(String(message))}</p>
                <div class="flex justify-end space-x-3">
                    <button id="ui-no" class="px-5 py-2 bg-gray-200 hover:bg-gray-300 rounded-lg font-semibold">Отмена</button>
                    <button id="ui-yes" class="px-5 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg font-semibold">Удалить</button>
                </div></div>`;
            document.body.appendChild(ov);
            const close = (v) => { ov.remove(); resolve(v); };
            ov.querySelector("#ui-no").onclick = () => close(false);
            ov.querySelector("#ui-yes").onclick = () => close(true);
            ov.onclick = (e) => { if (e.target === ov) close(false); };
        });
    }
    function uiPrompt(message) {
        return new Promise((resolve) => {
            const ov = _uiOverlay();
            ov.innerHTML = `<div class="bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full">
                <p class="text-gray-700 mb-4 whitespace-pre-line">${AppSec.escapeHtml(String(message))}</p>
                <input id="ui-prompt-input" type="text" autocomplete="off" class="w-full border-2 border-gray-200 rounded-lg px-4 py-2 mb-6 focus:border-indigo-500 focus:outline-none">
                <div class="flex justify-end space-x-3">
                    <button id="ui-cancel" class="px-5 py-2 bg-gray-200 hover:bg-gray-300 rounded-lg font-semibold">Отмена</button>
                    <button id="ui-ok" class="px-5 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg font-semibold">OK</button>
                </div></div>`;
            document.body.appendChild(ov);
            const inp = ov.querySelector("#ui-prompt-input"); inp.focus();
            const close = (v) => { ov.remove(); resolve(v); };
            ov.querySelector("#ui-cancel").onclick = () => close(null);
            ov.querySelector("#ui-ok").onclick = () => close(inp.value);
            inp.addEventListener("keydown", (e) => { if (e.key === "Enter") close(inp.value); if (e.key === "Escape") close(null); });
            ov.onclick = (e) => { if (e.target === ov) close(null); };
        });
    }

    async function loadUsers() {
        const E = AppSec.escapeHtml;
        tbody.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-gray-500">Загрузка...</td></tr>';
        try {
            const response = await AppSec.apiFetch("/api/admin/users");
            const data = await response.json();
            if (!data.success) {
                tbody.innerHTML = `<tr><td colspan="6" class="text-center py-4 text-red-500">${E(data.error || "Ошибка")}</td></tr>`;
                return;
            }
            if (!data.users || data.users.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-gray-500">Нет пользователей</td></tr>';
                return;
            }
            tbody.innerHTML = "";
            data.users.forEach((u) => {
                const tr = document.createElement("tr");
                tr.className = "border-b hover:bg-gray-50";
                const isMe = u.username === me.username;
                tr.innerHTML = `
                    <td class="px-4 py-2 font-medium">${E(u.username)}${isMe ? ' <span class="text-xs text-gray-500">(вы)</span>' : ""}</td>
                    <td class="px-4 py-2">${E((u.first_name || "") + " " + (u.last_name || ""))}</td>
                    <td class="px-4 py-2">${E(u.email || "—")}</td>
                    <td class="px-4 py-2 text-center">${u.is_admin ? "✅" : ""}</td>
                    <td class="px-4 py-2 text-center">${u.must_change_password ? "—" : "✅"}</td>
                    <td class="px-4 py-2 text-center space-x-2">
                        <button class="js-reset-pwd text-blue-600 hover:underline" data-user="${E(u.username)}">Сброс пароля</button>
                        ${isMe ? "" : `<button class="js-delete-user text-red-600 hover:underline" data-user="${E(u.username)}">Удалить</button>`}
                    </td>
                `;
                tbody.appendChild(tr);
            });
            tbody.querySelectorAll(".js-delete-user").forEach((btn) => {
                btn.addEventListener("click", () => deleteUser(btn.dataset.user));
            });
            tbody.querySelectorAll(".js-reset-pwd").forEach((btn) => {
                btn.addEventListener("click", () => resetPassword(btn.dataset.user));
            });
        } catch (_e) {
            tbody.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-red-500">Ошибка сети</td></tr>';
        }
    }

    async function deleteUser(username) {
        if (!(await uiConfirm(`Удалить пользователя "${username}"?`))) return;
        try {
            const response = await AppSec.apiFetch(`/api/admin/users/${encodeURIComponent(username)}`, {
                method: "DELETE",
            });
            const data = await response.json();
            if (!data.success) {
                await uiAlert(data.error || "Ошибка удаления", true);
                return;
            }
            await loadUsers();
        } catch (_e) {
            await uiAlert("Ошибка сети", true);
        }
    }

    async function resetPassword(username) {
        const newPwd = await uiPrompt(`Новый временный пароль для "${username}" (мин. 8 символов):`);
        if (!newPwd) return;
        if (newPwd.length < 8) {
            await uiAlert("Минимум 8 символов", true);
            return;
        }
        try {
            const response = await AppSec.apiFetch(`/api/admin/users/${encodeURIComponent(username)}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ reset_password: newPwd }),
            });
            const data = await response.json();
            if (!data.success) {
                await uiAlert(data.error || "Ошибка", true);
                return;
            }
            await uiAlert("Пароль сброшен. Передайте пользователю новый временный пароль.");
        } catch (_e) {
            await uiAlert("Ошибка сети", true);
        }
    }

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        cuError.classList.add("hidden");
        cuSuccess.classList.add("hidden");

        const payload = {
            username: document.getElementById("cu-username").value.trim(),
            email: document.getElementById("cu-email").value.trim() || null,
            first_name: document.getElementById("cu-first-name").value.trim(),
            last_name: document.getElementById("cu-last-name").value.trim(),
            temporary_password: document.getElementById("cu-temp-password").value,
            is_admin: document.getElementById("cu-is-admin").checked,
        };

        if (!/^[A-Za-z0-9_-]{3,32}$/.test(payload.username)) {
            showCreateError("Логин: 3–32 символа, латиница/цифры/_/-");
            return;
        }
        if (payload.temporary_password.length < 8) {
            showCreateError("Временный пароль должен быть не менее 8 символов");
            return;
        }

        try {
            const response = await AppSec.apiFetch("/api/admin/users", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (!data.success) {
                showCreateError(data.error || "Ошибка создания");
                return;
            }
            showCreateSuccess(`Пользователь "${data.user.username}" создан. Передайте ему временный пароль.`);
            form.reset();
            await loadUsers();
        } catch (_e) {
            showCreateError("Ошибка сети");
        }
    });

    // "Generate password" button — convenience for the admin while creating users.
    const btnGenPwd = document.getElementById("btn-gen-password");
    if (btnGenPwd) {
        btnGenPwd.addEventListener("click", () => {
            const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
            const arr = new Uint32Array(14);
            crypto.getRandomValues(arr);
            const pwd = Array.from(arr, (n) => alphabet[n % alphabet.length]).join("");
            const input = document.getElementById("cu-temp-password");
            input.value = pwd;
            input.focus();
            input.select();
        });
    }

    // "Refresh" button on the users table.
    const btnRefresh = document.getElementById("btn-refresh-users");
    if (btnRefresh) btnRefresh.addEventListener("click", () => loadUsers());

    const btnLogout = document.getElementById("btn-logout");
    if (btnLogout) {
        btnLogout.addEventListener("click", async () => {
            try { await fetch("/api/logout", { method: "POST", credentials: "include" }); } catch (_e) {}
            AppSec.clearCurrentUsername();
            window.location.href = "/";
        });
    }

    // ===== Audit log =====
    let auditPage = 1;
    const auditPageSize = 50;

    async function loadAuditActions() {
        try {
            const r = await AppSec.apiFetch("/api/admin/audit/actions");
            if (!r.ok) return;
            const data = await r.json();
            const select = document.getElementById("audit-filter-action");
            // Reset, keeping the default empty option in place.
            while (select.options.length > 1) select.remove(1);
            (data.actions || []).forEach((a) => {
                const opt = document.createElement("option");
                opt.value = a;
                opt.textContent = a;
                select.appendChild(opt);
            });
        } catch (_e) {}
    }

    function fmtTimestamp(iso) {
        if (!iso) return "—";
        const d = new Date(iso);
        if (Number.isNaN(d.getTime())) return iso;
        const pad = (n) => String(n).padStart(2, "0");
        return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    }

    function fmtDetails(details) {
        if (details === null || details === undefined || details === "") return "";
        try {
            const text = typeof details === "string" ? details : JSON.stringify(details);
            return text.length > 220 ? text.slice(0, 220) + "…" : text;
        } catch (_e) {
            return String(details);
        }
    }

    function buildAuditQueryString() {
        const params = new URLSearchParams();
        const actor = document.getElementById("audit-filter-actor").value.trim();
        const target = document.getElementById("audit-filter-target").value.trim();
        const action = document.getElementById("audit-filter-action").value;
        const success = document.getElementById("audit-filter-success").value;
        if (actor) params.set("actor", actor);
        if (target) params.set("target", target);
        if (action) params.set("action", action);
        if (success) params.set("success", success);
        params.set("page", auditPage);
        params.set("page_size", auditPageSize);
        return params.toString();
    }

    async function loadAudit() {
        const tbody = document.getElementById("audit-tbody");
        tbody.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-gray-500">Загрузка...</td></tr>';
        try {
            const qs = buildAuditQueryString();
            const r = await AppSec.apiFetch(`/api/admin/audit?${qs}`);
            if (!r.ok) {
                tbody.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-red-500">Ошибка загрузки</td></tr>';
                return;
            }
            const data = await r.json();
            const items = data.items || [];
            const E = AppSec.escapeHtml;

            if (items.length === 0) {
                tbody.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-gray-500">Нет записей</td></tr>';
            } else {
                tbody.innerHTML = "";
                items.forEach((row) => {
                    const tr = document.createElement("tr");
                    tr.className = "hover:bg-gray-50";
                    const successBadge = row.success
                        ? '<span class="px-2 py-0.5 rounded-full text-xs bg-green-100 text-green-800 font-semibold">✓</span>'
                        : '<span class="px-2 py-0.5 rounded-full text-xs bg-red-100 text-red-800 font-semibold">✗</span>';
                    tr.innerHTML = `
                        <td class="px-4 py-2 text-gray-600 whitespace-nowrap">${E(fmtTimestamp(row.timestamp))}</td>
                        <td class="px-4 py-2 font-mono text-xs">${E(row.action)}</td>
                        <td class="px-4 py-2 text-center">${successBadge}</td>
                        <td class="px-4 py-2">${E(row.actor || "—")}</td>
                        <td class="px-4 py-2">${E(row.target || "—")}</td>
                        <td class="px-4 py-2 font-mono text-xs">${E((row.session_id || "").slice(0, 8) || "—")}</td>
                        <td class="px-4 py-2 text-gray-500 text-xs">${E(row.ip || "—")}</td>
                        <td class="px-4 py-2 text-gray-500 text-xs" title="${E(JSON.stringify(row.details || ""))}">${E(fmtDetails(row.details))}</td>
                    `;
                    tbody.appendChild(tr);
                });
            }

            const total = data.total || 0;
            const start = (auditPage - 1) * auditPageSize + (items.length > 0 ? 1 : 0);
            const end = (auditPage - 1) * auditPageSize + items.length;
            document.getElementById("audit-showing").textContent = `${start}-${end}`;
            document.getElementById("audit-total").textContent = total;
            document.getElementById("audit-page-info").textContent = `Стр ${auditPage}`;
            document.getElementById("audit-prev").disabled = auditPage <= 1;
            document.getElementById("audit-next").disabled = end >= total;
        } catch (_e) {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-red-500">Ошибка сети</td></tr>';
        }
    }

    document.getElementById("btn-audit-apply").addEventListener("click", () => {
        auditPage = 1;
        loadAudit();
    });
    document.getElementById("audit-prev").addEventListener("click", () => {
        if (auditPage > 1) {
            auditPage--;
            loadAudit();
        }
    });
    document.getElementById("audit-next").addEventListener("click", () => {
        auditPage++;
        loadAudit();
    });
    document.getElementById("btn-audit-export").addEventListener("click", () => {
        const qs = buildAuditQueryString();
        // Streamed file download — browser handles it via Content-Disposition.
        window.location.href = `/api/admin/audit/export.xlsx?${qs}`;
    });

    await loadAuditActions();
    await loadAudit();
});
