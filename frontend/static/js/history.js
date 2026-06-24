// history.js — cookie-based auth via AppSec.apiFetch.

document.addEventListener("DOMContentLoaded", () => {
    const username = AppSec.getCurrentUsername();
    if (!username) {
        window.location.href = "/";
        return;
    }
    const currentUserElement = document.getElementById("current-user");
    if (currentUserElement) currentUserElement.textContent = username;

    // ===== КАСТОМНОЕ МОДАЛЬНОЕ ОКНО БЕЗ МЕРЦАНИЯ =====
    function showConfirmModal(message, onConfirm) {
        const overlay = document.createElement("div");
        overlay.className = "fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center";
        overlay.style.animation = "fadeIn 0.2s ease-out";

        const modal = document.createElement("div");
        modal.className = "bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full mx-4";
        modal.style.animation = "slideUp 0.3s ease-out";

        modal.innerHTML = `
            <div class="text-center">
                <div class="mx-auto flex items-center justify-center h-16 w-16 rounded-full bg-red-100 mb-4">
                    <svg class="h-8 w-8 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
                    </svg>
                </div>
                <h3 class="text-xl font-bold text-gray-900 mb-3">Подтверждение удаления</h3>
                <p class="text-gray-600 mb-6">${AppSec.escapeHtml(String(message)).replace(/\n/g,"<br>")}</p>
                <div class="flex space-x-3 justify-center">
                    <button id="modal-cancel" class="px-6 py-3 bg-gray-200 hover:bg-gray-300 text-gray-800 rounded-lg font-semibold transition-all">
                        Отмена
                    </button>
                    <button id="modal-confirm" class="px-6 py-3 bg-red-600 hover:bg-red-700 text-white rounded-lg font-semibold transition-all">
                        Удалить
                    </button>
                </div>
            </div>
        `;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        const cancelBtn = modal.querySelector("#modal-cancel");
        const confirmBtn = modal.querySelector("#modal-confirm");

        let isClosing = false;

        const closeModal = () => {
            if (isClosing) return;
            isClosing = true;

            overlay.style.animation = "fadeOut 0.2s ease-out";
            setTimeout(() => {
                if (overlay.parentNode) {
                    overlay.remove();
                }
            }, 200);
        };

        cancelBtn.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeModal();
        };

        overlay.onclick = (e) => {
            if (e.target === overlay) {
                e.preventDefault();
                e.stopPropagation();
                closeModal();
            }
        };

        confirmBtn.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeModal();
            setTimeout(() => onConfirm(), 250);
        };
    }

    function showSuccessModal(message) {
        const overlay = document.createElement("div");
        overlay.className = "fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center";
        overlay.style.animation = "fadeIn 0.2s ease-out";

        const modal = document.createElement("div");
        modal.className = "bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full mx-4";
        modal.style.animation = "slideUp 0.3s ease-out";

        modal.innerHTML = `
            <div class="text-center">
                <div class="mx-auto flex items-center justify-center h-16 w-16 rounded-full bg-green-100 mb-4">
                    <svg class="h-8 w-8 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
                    </svg>
                </div>
                <h3 class="text-xl font-bold text-gray-900 mb-3">Успешно</h3>
                <p class="text-gray-600 mb-6">${AppSec.escapeHtml(String(message)).replace(/\n/g,"<br>")}</p>
                <button id="modal-ok" class="px-6 py-3 bg-green-600 hover:bg-green-700 text-white rounded-lg font-semibold transition-all">
                    OK
                </button>
            </div>
        `;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        const okBtn = modal.querySelector("#modal-ok");

        let isClosing = false;

        const closeModal = () => {
            if (isClosing) return;
            isClosing = true;

            overlay.style.animation = "fadeOut 0.2s ease-out";
            setTimeout(() => {
                if (overlay.parentNode) {
                    overlay.remove();
                }
            }, 200);
        };

        okBtn.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeModal();
        };

        overlay.onclick = (e) => {
            if (e.target === overlay) {
                e.preventDefault();
                e.stopPropagation();
                closeModal();
            }
        };

        const handleEsc = (e) => {
            if (e.key === "Escape") {
                closeModal();
                document.removeEventListener("keydown", handleEsc);
            }
        };
        document.addEventListener("keydown", handleEsc);
    }

    function showErrorModal(message) {
        const overlay = document.createElement("div");
        overlay.className = "fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center";
        overlay.style.animation = "fadeIn 0.2s ease-out";

        const modal = document.createElement("div");
        modal.className = "bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full mx-4";
        modal.style.animation = "slideUp 0.3s ease-out";

        modal.innerHTML = `
            <div class="text-center">
                <div class="mx-auto flex items-center justify-center h-16 w-16 rounded-full bg-red-100 mb-4">
                    <svg class="h-8 w-8 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
                    </svg>
                </div>
                <h3 class="text-xl font-bold text-gray-900 mb-3">Ошибка</h3>
                <p class="text-gray-600 mb-6">${AppSec.escapeHtml(String(message)).replace(/\n/g,"<br>")}</p>
                <button id="modal-ok" class="px-6 py-3 bg-red-600 hover:bg-red-700 text-white rounded-lg font-semibold transition-all">
                    OK
                </button>
            </div>
        `;

        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        const okBtn = modal.querySelector("#modal-ok");

        let isClosing = false;

        const closeModal = () => {
            if (isClosing) return;
            isClosing = true;

            overlay.style.animation = "fadeOut 0.2s ease-out";
            setTimeout(() => {
                if (overlay.parentNode) {
                    overlay.remove();
                }
            }, 200);
        };

        okBtn.onclick = (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeModal();
        };

        overlay.onclick = (e) => {
            if (e.target === overlay) {
                e.preventDefault();
                e.stopPropagation();
                closeModal();
            }
        };

        const handleEsc = (e) => {
            if (e.key === "Escape") {
                closeModal();
                document.removeEventListener("keydown", handleEsc);
            }
        };
        document.addEventListener("keydown", handleEsc);
    }

    const styleSheet = document.createElement("style");
    styleSheet.textContent = `
        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }
        @keyframes fadeOut {
            from { opacity: 1; }
            to { opacity: 0; }
        }
        @keyframes slideUp {
            from {
                opacity: 0;
                transform: translateY(20px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }
        @keyframes slideOutLeft {
            from {
                opacity: 1;
                transform: translateX(0);
                max-height: 500px;
            }
            to {
                opacity: 0;
                transform: translateX(-100%);
                max-height: 0;
            }
        }
        .row-container-deleting {
            overflow: hidden;
            animation: slideOutLeft 0.5s ease-out forwards;
        }
    `;
    document.head.appendChild(styleSheet);

    // ===== МЕНЮ TOGGLE =====
    const menuToggle = document.getElementById("menu-toggle");
    const sidebar = document.getElementById("sidebar");
    const menuOverlay = document.getElementById("menu-overlay");
    const mainContent = document.getElementById("main-content");

    let menuOpen = false;

    function openMenu() {
        sidebar.classList.remove("-translate-x-full");
        sidebar.classList.add("translate-x-0");
        menuOverlay.classList.remove("hidden");
        if (mainContent) {
            mainContent.classList.remove("ml-16");
            mainContent.classList.add("ml-80");
        }
        menuOpen = true;
    }

    function closeMenu() {
        sidebar.classList.add("-translate-x-full");
        sidebar.classList.remove("translate-x-0");
        menuOverlay.classList.add("hidden");
        if (mainContent) {
            mainContent.classList.remove("ml-80");
            mainContent.classList.add("ml-16");
        }
        menuOpen = false;
    }

    if (menuToggle) {
        menuToggle.addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (menuOpen) closeMenu();
            else openMenu();
        });
    }

    if (menuOverlay) menuOverlay.addEventListener("click", closeMenu);

    // ===== ПЕРЕМЕННЫЕ СОСТОЯНИЯ =====
    let allSessions = [];
    let filteredSessions = [];
    let currentExpandedRow = null;
    let currentDetailSession = null;
    let currentDetailResults = [];
    let currentDetailPage = 1;
    let detailPageSize = 10;

    // ===== DOM ЭЛЕМЕНТЫ =====
    const historyListView = document.getElementById("history-list-view");
    const historyDetailView = document.getElementById("history-detail-view");
    const historyListContainer = document.getElementById("history-list-container");
    const emptyState = document.getElementById("empty-state");
    const loadingState = document.getElementById("loading-state");

    const searchCompany = document.getElementById("search-company");
    const filterMethod = document.getElementById("filter-method");
    const filterPeriod = document.getElementById("filter-period");

    const backToListBtn = document.getElementById("back-to-list");

    // ===== ЗАГРУЗКА ИСТОРИИ =====
    async function loadHistory() {
        loadingState.classList.remove("hidden");
        emptyState.classList.add("hidden");
        historyListContainer.innerHTML = "";

        try {
            const response = await AppSec.apiFetch(`/api/history/${encodeURIComponent(username)}`);
            const data = await response.json();

            if (data.success) {
                allSessions = (data.sessions || []).filter(session => !session.deleted_by_user);
                filteredSessions = allSessions;
                renderHistoryList();
            } else {
                console.error("Ошибка загрузки истории:", data.error);
                emptyState.classList.remove("hidden");
            }
        } catch (error) {
            console.error("Ошибка загрузки истории:", error);
            emptyState.classList.remove("hidden");
        } finally {
            loadingState.classList.add("hidden");
        }
    }

    // ===== ОТОБРАЖЕНИЕ СПИСКА =====
    function renderHistoryList() {
        historyListContainer.innerHTML = "";

        if (filteredSessions.length === 0) {
            emptyState.classList.remove("hidden");
            return;
        }

        emptyState.classList.add("hidden");

        filteredSessions.forEach((session, index) => {
            const rowContainer = document.createElement("div");
            rowContainer.className = "border-b border-gray-200";
            rowContainer.id = `row-container-${session.session_id}`;

            const row = document.createElement("div");
            row.className = "history-row px-6 py-4 grid grid-cols-7 gap-4 items-center";
            row.dataset.sessionId = session.session_id;

            const E = AppSec.escapeHtml;

            const methodBadge = session.session_type === "photo_matching"
                ? '<span class="px-3 py-1 rounded-full text-xs font-bold bg-indigo-100 text-indigo-800">📸 Через фото</span>'
                : '<span class="px-3 py-1 rounded-full text-xs font-bold bg-blue-100 text-blue-800">🔗 Google Drive</span>';

            const statusBadge = session.status === "completed"
                ? '<span class="px-3 py-1 rounded-full text-xs font-bold bg-green-100 text-green-800">✓ Завершено</span>'
                : '<span class="px-3 py-1 rounded-full text-xs font-bold bg-yellow-100 text-yellow-800">⏳ В процессе</span>';

            const matchedInfo = session.summary
                ? `${session.summary.matched || 0} / ${session.summary.total_employees || 0}`
                : '-';

            const uploadStatus = session.upload_status || "not_uploaded";
            let uploadBadge = '';
            if (uploadStatus === "uploaded") {
                uploadBadge = '<span class="px-3 py-1 rounded-full text-xs font-bold bg-green-100 text-green-800">✅ Загружено</span>';
            } else if (uploadStatus === "settings_saved") {
                uploadBadge = '<span class="px-3 py-1 rounded-full text-xs font-bold bg-yellow-100 text-yellow-800">💾 Данные сохранены</span>';
            } else if (uploadStatus === "error") {
                uploadBadge = '<span class="px-3 py-1 rounded-full text-xs font-bold bg-red-100 text-red-800">❌ Ошибка</span>';
            } else {
                uploadBadge = '<span class="px-3 py-1 rounded-full text-xs font-bold bg-gray-100 text-gray-800">Не загружено</span>';
            }

            row.innerHTML = `
                <div class="col-span-2">
                    <div class="font-semibold text-gray-800">${E(session.company_name) || "Без названия"}</div>
                </div>
                <div>
                    <div class="text-gray-800">${E(formatDate(session.created_at))}</div>
                    <div class="text-sm text-gray-500">${E(formatTime(session.created_at))}</div>
                </div>
                <div class="text-center">${methodBadge}</div>
                <div class="text-center">
                    <div class="font-semibold text-gray-800">${E(matchedInfo)}</div>
                </div>
                <div class="text-center">${uploadBadge}</div>
                <div class="text-center">${statusBadge}</div>
            `;

            const actionPanel = document.createElement("div");
            actionPanel.className = "action-buttons bg-gray-50 px-6 border-t border-gray-200";
            actionPanel.style.maxHeight = "0";
            actionPanel.style.opacity = "0";
            actionPanel.style.overflow = "hidden";
            actionPanel.innerHTML = `
                <div class="py-4 flex space-x-3 justify-start pl-6">
                    <button class="js-view-btn bg-indigo-600 hover:bg-indigo-700 text-white px-6 py-2 rounded-lg font-semibold transition-all inline-flex items-center space-x-2">
                        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                        </svg>
                        <span>Посмотреть</span>
                    </button>
                    <button class="js-upload-btn bg-blue-600 hover:bg-blue-700 text-white px-6 py-2 rounded-lg font-semibold transition-all inline-flex items-center space-x-2">
                        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
                        </svg>
                        <span>Загрузить</span>
                    </button>
                    <button class="js-delete-btn bg-red-600 hover:bg-red-700 text-white px-6 py-2 rounded-lg font-semibold transition-all inline-flex items-center space-x-2">
                        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                        </svg>
                        <span>Удалить</span>
                    </button>
                </div>
            `;
            const sid = session.session_id;
            actionPanel.querySelector(".js-view-btn").addEventListener("click", (e) => { e.stopPropagation(); window.viewSessionDetails(sid); });
            actionPanel.querySelector(".js-upload-btn").addEventListener("click", (e) => { e.stopPropagation(); window.uploadToSession(sid); });
            actionPanel.querySelector(".js-delete-btn").addEventListener("click", (e) => { e.stopPropagation(); window.deleteSession(sid); });

            row.addEventListener("click", () => toggleRow(row, actionPanel));

            rowContainer.appendChild(row);
            rowContainer.appendChild(actionPanel);
            historyListContainer.appendChild(rowContainer);
        });
    }

    function toggleRow(row, actionPanel) {
        const sessionId = row.dataset.sessionId;

        if (currentExpandedRow === sessionId) {
            row.classList.remove("expanded");
            actionPanel.style.maxHeight = "0";
            actionPanel.style.opacity = "0";
            currentExpandedRow = null;
        } else {
            if (currentExpandedRow) {
                const prevRow = document.querySelector(`[data-session-id="${currentExpandedRow}"]`);
                const prevPanel = prevRow.nextElementSibling;
                prevRow.classList.remove("expanded");
                prevPanel.style.maxHeight = "0";
                prevPanel.style.opacity = "0";
            }

            row.classList.add("expanded");
            actionPanel.style.maxHeight = "200px";
            actionPanel.style.opacity = "1";
            currentExpandedRow = sessionId;
        }
    }

    function formatDate(dateStr) {
        const date = new Date(dateStr);
        const day = String(date.getDate()).padStart(2, '0');
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const year = date.getFullYear();
        return `${day}.${month}.${year}`;
    }

    function formatTime(dateStr) {
        const date = new Date(dateStr);
        const hours = String(date.getHours()).padStart(2, '0');
        const minutes = String(date.getMinutes()).padStart(2, '0');
        return `${hours}:${minutes}`;
    }

    function applyFilters() {
        const searchText = searchCompany.value.toLowerCase();
        const methodFilter = filterMethod.value;
        const periodFilter = filterPeriod.value;

        filteredSessions = allSessions.filter(session => {
            const matchesCompany = !searchText ||
                (session.company_name && session.company_name.toLowerCase().includes(searchText));

            const matchesMethod = methodFilter === "all" || session.session_type === methodFilter;

            let matchesPeriod = true;
            if (periodFilter !== "all") {
                const sessionDate = new Date(session.created_at);
                const now = new Date();

                if (periodFilter === "today") {
                    matchesPeriod = sessionDate.toDateString() === now.toDateString();
                } else if (periodFilter === "week") {
                    const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
                    matchesPeriod = sessionDate >= weekAgo;
                } else if (periodFilter === "month") {
                    const monthAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
                    matchesPeriod = sessionDate >= monthAgo;
                }
            }

            return matchesCompany && matchesMethod && matchesPeriod;
        });

        currentExpandedRow = null;
        renderHistoryList();
    }

    if (searchCompany) searchCompany.addEventListener("input", applyFilters);
    if (filterMethod) filterMethod.addEventListener("change", applyFilters);
    if (filterPeriod) filterPeriod.addEventListener("change", applyFilters);

    // ===== ПРОСМОТР ДЕТАЛЕЙ СЕССИИ =====
    window.viewSessionDetails = async function(sessionId) {
        try {
            const response = await AppSec.apiFetch(`/api/history/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`);
            const data = await response.json();

            if (data.success) {
                currentDetailSession = data.session;
                currentDetailResults = data.results || [];
                currentDetailPage = 1;

                showDetailView();
            } else {
                showErrorModal("Ошибка загрузки деталей: " + data.error);
            }
        } catch (error) {
            console.error("Ошибка загрузки деталей:", error);
            showErrorModal("Ошибка загрузки деталей сессии");
        }
    };

    window.uploadToSession = function(sessionId) {
        window.location.href = `/upload?session=${encodeURIComponent(sessionId)}`;
    };

    window.deleteSession = async function(sessionId) {
        showConfirmModal(
            "Вы уверены что хотите удалить это сопоставление?<br><br>Оно исчезнет из вашего списка, но останется в системе.",
            async () => {
                try {
                    const rowContainer = document.getElementById(`row-container-${sessionId}`);
                    if (!rowContainer) {
                        showErrorModal("Ошибка: строка не найдена");
                        return;
                    }
                    rowContainer.classList.add("row-container-deleting");

                    const response = await AppSec.apiFetch(
                        `/api/history/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`,
                        { method: "DELETE" }
                    );

                    const data = await response.json();

                    if (data.success) {
                        setTimeout(() => {
                            console.log("✅ Удаление из массивов и DOM");

                            allSessions = allSessions.filter(s => s.session_id !== sessionId);
                            filteredSessions = filteredSessions.filter(s => s.session_id !== sessionId);

                            rowContainer.remove();

                            if (filteredSessions.length === 0) {
                                emptyState.classList.remove("hidden");
                            }

                            showSuccessModal("Сопоставление успешно удалено");
                        }, 500);
                    } else {
                        rowContainer.classList.remove("row-container-deleting");
                        showErrorModal("Ошибка удаления: " + data.error);
                    }
                } catch (error) {
                    console.error("❌ Ошибка удаления:", error);
                    showErrorModal("Ошибка удаления сессии: " + error.message);
                }
            }
        );
    };

    function showDetailView() {
        historyListView.classList.add("hidden");
        historyDetailView.classList.remove("hidden");

        document.getElementById("detail-company").textContent = currentDetailSession.company_name || "Без названия";
        document.getElementById("detail-date").textContent = `${formatDate(currentDetailSession.created_at)} в ${formatTime(currentDetailSession.created_at)}`;

        const methodText = currentDetailSession.session_type === "photo_matching" ? "Через фото" : "Google Drive";
        document.getElementById("detail-method").textContent = methodText;

        const statusText = currentDetailSession.status === "completed" ? "Завершено" : "В процессе";
        document.getElementById("detail-status").textContent = statusText;

        renderDetailSummary();

        document.getElementById("detail-download-excel").onclick = () => {
            const link = document.createElement('a');
            link.href = `/api/download-results/${currentDetailSession.session_id}`;
            link.download = `results_${currentDetailSession.session_id}.xlsx`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        };

        document.getElementById("detail-download-zip").onclick = () => {
            const link = document.createElement('a');
            link.href = `/api/download-photos/${currentDetailSession.session_id}`;
            link.download = `photos_${currentDetailSession.session_id}.zip`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        };

        renderDetailTable();
    }

    function renderDetailSummary() {
        const summary = currentDetailSession.summary || {};
        const isPhotoMethod = currentDetailSession.session_type === "photo_matching";

        const totalLabel = isPhotoMethod ? "Всего фото" : "Всего ссылок";
        const totalValue = isPhotoMethod ? (summary.total_photos || 0) : (summary.total_links || 0);

        // Блок ИИ-проверки — показываем, если она была включена при этом запуске.
        const aiBlock = summary.ai_enabled ? `
            <div class="mt-4 bg-gradient-to-br from-teal-500 to-cyan-600 p-6 rounded-xl shadow-lg text-white">
                <div class="text-sm opacity-90 mb-2">🤖 ИИ-проверка спорных совпадений (70–85%)</div>
                <div class="flex flex-wrap gap-x-8 gap-y-2 text-base">
                    <div><span class="opacity-80">Проверено:</span> <span class="font-bold">${summary.ai_checked || 0}</span></div>
                    <div><span class="opacity-80">Подтверждено:</span> <span class="font-bold">${summary.ai_confirmed || 0}</span></div>
                    <div><span class="opacity-80">Отклонено:</span> <span class="font-bold">${summary.ai_rejected || 0}</span></div>
                    ${summary.ai_undecided ? `<div><span class="opacity-80">Не решено:</span> <span class="font-bold">${summary.ai_undecided}</span></div>` : ""}
                </div>
            </div>` : "";

        const summaryHTML = `
            <div class="grid grid-cols-5 gap-4 mb-4">
                <div class="bg-gradient-to-br from-blue-500 to-blue-600 p-6 rounded-xl shadow-lg text-white">
                    <div class="text-sm opacity-90 mb-1">${totalLabel}</div>
                    <div class="text-4xl font-bold">${totalValue}</div>
                </div>
                <div class="bg-gradient-to-br from-purple-500 to-purple-600 p-6 rounded-xl shadow-lg text-white">
                    <div class="text-sm opacity-90 mb-1">Сотрудников</div>
                    <div class="text-4xl font-bold">${summary.total_employees || 0}</div>
                </div>
                <div class="bg-gradient-to-br from-green-500 to-green-600 p-6 rounded-xl shadow-lg text-white">
                    <div class="text-sm opacity-90 mb-1">Сопоставлено</div>
                    <div class="text-4xl font-bold">${summary.matched || 0}</div>
                </div>
                <div class="bg-gradient-to-br from-yellow-500 to-yellow-600 p-6 rounded-xl shadow-lg text-white">
                    <div class="text-sm opacity-90 mb-1">Не найдено</div>
                    <div class="text-4xl font-bold">${summary.not_found || 0}</div>
                </div>
                <div class="bg-gradient-to-br from-red-500 to-red-600 p-6 rounded-xl shadow-lg text-white">
                    <div class="text-sm opacity-90 mb-1">Ошибки</div>
                    <div class="text-4xl font-bold">${summary.errors || 0}</div>
                </div>
            </div>
            <div class="bg-gradient-to-br from-indigo-500 to-purple-600 p-6 rounded-xl shadow-lg text-white">
                <div class="text-sm opacity-90 mb-1">Средний % совпадения</div>
                <div class="text-3xl font-bold">${(summary.avg_match_percent || 0).toFixed(1)}%</div>
            </div>
            ${aiBlock}
        `;

        document.getElementById("detail-summary").innerHTML = summaryHTML;
    }

    function renderDetailTable() {
        const isPhotoMethod = currentDetailSession.session_type === "photo_matching";

        const tableHead = document.getElementById("detail-table-head");
        if (isPhotoMethod) {
            tableHead.innerHTML = `
                <tr>
                    <th class="px-6 py-4 text-left font-semibold">ID сотрудника</th>
                    <th class="px-6 py-4 text-left font-semibold">ФИО Excel</th>
                    <th class="px-6 py-4 text-center font-semibold">% совпадения</th>
                    <th class="px-6 py-4 text-center font-semibold">Статус</th>
                    <th class="px-6 py-4 text-center font-semibold">Действия</th>
                </tr>
            `;
        } else {
            tableHead.innerHTML = `
                <tr>
                    <th class="px-6 py-4 text-left font-semibold">ID сотрудника</th>
                    <th class="px-6 py-4 text-left font-semibold">ФИО Excel</th>
                    <th class="px-6 py-4 text-left font-semibold">ФИО (система)</th>
                    <th class="px-6 py-4 text-center font-semibold">Ссылка на фото</th>
                    <th class="px-6 py-4 text-center font-semibold">% совпадения</th>
                    <th class="px-6 py-4 text-center font-semibold">Статус</th>
                    <th class="px-6 py-4 text-center font-semibold">Действия</th>
                </tr>
            `;
        }

        renderDetailTablePage();
    }

    function renderDetailTablePage() {
        const statusFilter = document.getElementById("detail-status-filter").value;
        const searchEl = document.getElementById("detail-search");
        const search = (searchEl ? searchEl.value : "").trim().toLowerCase();
        const pageSize = parseInt(document.getElementById("detail-page-size").value);

        let filtered = currentDetailResults;
        if (statusFilter !== "all") {
            filtered = filtered.filter(item => item.status === statusFilter);
        }
        if (search) {
            filtered = filtered.filter((item) => {
                const haystack = [item.fio_excel, item.fio_system, item.file_photo, item.employee_id]
                    .filter(Boolean)
                    .join(" ")
                    .toLowerCase();
                return haystack.includes(search);
            });
        }

        const start = (currentDetailPage - 1) * pageSize;
        const end = start + pageSize;
        const pageData = filtered.slice(start, end);

        const tbody = document.getElementById("detail-table-body");
        tbody.innerHTML = "";

        const isPhotoMethod = currentDetailSession.session_type === "photo_matching";

        if (pageData.length === 0) {
            const cols = isPhotoMethod ? 5 : 7;
            tbody.innerHTML = `
                <tr>
                    <td colspan="${cols}" class="text-center py-4 text-gray-500">
                    Нет данных для отображения
                    </td>
                </tr>
            `;
            return;
        }

        pageData.forEach(item => {
            const row = document.createElement("tr");
            row.className = "border-b hover:bg-gray-50";

            const statusBadge = getStatusBadge(item.status);
            const percentColor = getPercentColor(item.match_percent || 0);
            const E = AppSec.escapeHtml;

            const actionHTML = item.action
                ? `<button data-photo="${E(item.action)}" class="js-view-photo bg-blue-500 hover:bg-blue-600 text-white px-3 py-1 rounded text-sm">Просмотр</button>`
                : '-';

            if (isPhotoMethod) {
                row.innerHTML = `
                    <td class="px-6 py-4">${E(item.employee_id) || "-"}</td>
                    <td class="px-6 py-4">${E(item.fio_excel) || "-"}</td>
                    <td class="px-6 py-4 text-center">
                        <span class="font-semibold ${percentColor}">${(item.match_percent || 0).toFixed(1)}%</span>
                    </td>
                    <td class="px-6 py-4 text-center">${statusBadge}</td>
                    <td class="px-6 py-4 text-center">${actionHTML}</td>
                `;
            } else {
                const photoLinkHTML = (item.photo_link && AppSec.isHttpUrl(item.photo_link))
                    ? `<a href="${E(item.photo_link)}" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:text-blue-800 underline">Открыть фото</a>`
                    : '-';

                row.innerHTML = `
                    <td class="px-6 py-4">${E(item.employee_id) || "-"}</td>
                    <td class="px-6 py-4">${E(item.fio_excel) || "-"}</td>
                    <td class="px-6 py-4">${E(item.fio_system) || "-"}</td>
                    <td class="px-6 py-4 text-center">${photoLinkHTML}</td>
                    <td class="px-6 py-4 text-center">
                        <span class="font-semibold ${percentColor}">${(item.match_percent || 0).toFixed(1)}%</span>
                    </td>
                    <td class="px-6 py-4 text-center">${statusBadge}</td>
                    <td class="px-6 py-4 text-center">${actionHTML}</td>
                `;
            }

            const btn = row.querySelector(".js-view-photo");
            if (btn) btn.addEventListener("click", () => window.viewPhoto(btn.dataset.photo));

            tbody.appendChild(row);
        });

        updateDetailPagination(filtered.length, pageSize);
    }

    function getStatusBadge(status) {
        const badges = {
            "matched": '<span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-green-100 text-green-800"><svg class="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd"></path></svg>Сопоставлено</span>',
            "no_photo": '<span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-gray-100 text-gray-800"><svg class="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clip-rule="evenodd"></path></svg>Нет фото</span>',
            "not_matched": '<span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-red-100 text-red-800"><svg class="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd"></path></svg>Не найдено</span>',
            "no_link": '<span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold bg-yellow-100 text-yellow-800"><svg class="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"></path></svg>Нет ссылки</span>'
        };
        return badges[status] || '<span class="px-3 py-1 rounded-full text-xs font-bold bg-gray-100 text-gray-800">-</span>';
    }

    function getPercentColor(percent) {
        if (percent >= 90) return "text-green-600";
        if (percent >= 70) return "text-blue-600";
        if (percent >= 50) return "text-yellow-600";
        return "text-red-600";
    }

    function updateDetailPagination(totalFiltered, pageSize) {
        const totalPages = Math.ceil(totalFiltered / pageSize);
        const start = (currentDetailPage - 1) * pageSize + 1;
        const end = Math.min(currentDetailPage * pageSize, totalFiltered);

        document.getElementById("detail-showing-range").textContent = `${start}-${end}`;
        document.getElementById("detail-total-results").textContent = totalFiltered;
        document.getElementById("detail-page-info").textContent = `Стр ${currentDetailPage} из ${totalPages}`;

        const prevBtn = document.getElementById("detail-prev-page");
        const nextBtn = document.getElementById("detail-next-page");

        prevBtn.disabled = currentDetailPage === 1;
        nextBtn.disabled = currentDetailPage >= totalPages;
    }

    window.viewPhoto = function(photoPath) {
        if (typeof photoPath !== "string" || !photoPath) return;
        const sid = currentDetailSession ? currentDetailSession.session_id : null;
        if (!sid) return;
        const url = `/api/photo?path=${encodeURIComponent(photoPath)}&session=${encodeURIComponent(sid)}`;
        window.open(url, "_blank", "noopener,noreferrer");
    };

    backToListBtn.addEventListener("click", () => {
        historyDetailView.classList.add("hidden");
        historyListView.classList.remove("hidden");
        currentDetailSession = null;
        currentDetailResults = [];
    });

    document.getElementById("detail-status-filter").addEventListener("change", () => {
        currentDetailPage = 1;
        renderDetailTablePage();
    });

    const detailSearch = document.getElementById("detail-search");
    if (detailSearch) {
        detailSearch.addEventListener("input", () => {
            currentDetailPage = 1;
            renderDetailTablePage();
        });
    }

    document.getElementById("detail-page-size").addEventListener("change", () => {
        currentDetailPage = 1;
        renderDetailTablePage();
    });

    document.getElementById("detail-prev-page").addEventListener("click", () => {
        if (currentDetailPage > 1) {
            currentDetailPage--;
            renderDetailTablePage();
        }
    });

    document.getElementById("detail-next-page").addEventListener("click", () => {
        currentDetailPage++;
        renderDetailTablePage();
    });

    loadHistory();
});