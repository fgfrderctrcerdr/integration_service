// Frontend security helpers shared across pages.
//
// `escapeHtml` is the canonical way to interpolate user data into innerHTML.
// `safeText` / `safeAttr` cover specific cases.
// `apiFetch` wraps fetch with `credentials: include` so the JWT cookie is
// always sent and never read from JS. The cookie is httpOnly anyway.

(function (global) {
    "use strict";

    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;")
            .replace(/`/g, "&#96;");
    }

    function escapeAttr(value) {
        // Same as escapeHtml — HTML attribute context, double-quoted only.
        return escapeHtml(value);
    }

    function safeText(node, value) {
        if (!node) return;
        node.textContent = value === null || value === undefined ? "" : String(value);
    }

    function isHttpUrl(value) {
        if (typeof value !== "string") return false;
        try {
            const u = new URL(value, window.location.origin);
            return u.protocol === "https:" || u.protocol === "http:";
        } catch (_e) {
            return false;
        }
    }

    /**
     * Authenticated fetch.
     *
     * - Always sends cookies (`credentials: 'include'`) so the httpOnly JWT
     *   cookie travels with every request.
     * - On 401 by default: redirect to "/" (the user is no longer logged in).
     *   Pass `silentAuthFail: true` for background pollers — they should NOT
     *   yank the page out from under the user just because one polling tick
     *   raced with a token refresh / expiry.
     */
    async function apiFetch(url, options) {
        options = options || {};
        const { silentAuthFail, ...rest } = options;
        const init = {
            ...rest,
            credentials: "include",
            headers: { ...(rest.headers || {}) },
        };
        const response = await fetch(url, init);
        if (response.status === 401 && !silentAuthFail) {
            try { await fetch("/api/logout", { method: "POST", credentials: "include" }); } catch (_e) {}
            window.location.href = "/";
        }
        return response;
    }

    /**
     * Returns the current username from a non-sensitive marker cookie or
     * sessionStorage. The actual JWT lives in an httpOnly cookie and is
     * inaccessible to JS, which is the point.
     */
    function getCurrentUsername() {
        return sessionStorage.getItem("currentUser") || localStorage.getItem("currentUser") || null;
    }

    function setCurrentUsername(username) {
        if (username) {
            sessionStorage.setItem("currentUser", username);
            localStorage.setItem("currentUser", username); // back-compat
        }
    }

    function clearCurrentUsername() {
        sessionStorage.removeItem("currentUser");
        localStorage.removeItem("currentUser");
    }

    /**
     * If the current page has a #nav-admin-item element (sidebar nav link for
     * the admin panel) and the logged-in user is an admin, reveal it.
     * Runs once per page load on DOMContentLoaded.
     */
    async function revealAdminNavIfAdmin() {
        const adminItem = document.getElementById("nav-admin-item");
        if (!adminItem || !adminItem.classList.contains("hidden")) return;
        try {
            const r = await fetch("/api/auth/me", { credentials: "include" });
            if (!r.ok) return;
            const data = await r.json();
            if (data && data.authenticated && data.is_admin) {
                adminItem.classList.remove("hidden");
            }
        } catch (_e) {}
    }

    document.addEventListener("DOMContentLoaded", revealAdminNavIfAdmin);

    global.AppSec = {
        escapeHtml,
        escapeAttr,
        safeText,
        isHttpUrl,
        apiFetch,
        getCurrentUsername,
        setCurrentUsername,
        clearCurrentUsername,
    };
})(window);
