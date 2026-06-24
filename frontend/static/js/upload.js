// upload.js — cookie-based auth via AppSec.apiFetch.
// External-server password is never stored on the backend; user re-enters it
// each time they click "Upload to server".

document.addEventListener("DOMContentLoaded", () => {
    const username = AppSec.getCurrentUsername();
    if (!username) {
        window.location.href = "/";
        return;
    }

    const params = new URLSearchParams(window.location.search);
    const sessionId = params.get("session");
    if (!sessionId || !/^[A-Za-z0-9_-]{1,64}$/.test(sessionId)) {
        alert("Ошибка: некорректный session_id");
        window.location.href = "/history";
        return;
    }

    document.getElementById("session-id").textContent = sessionId;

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

    // ===== ЗАГРУЗКА ДАННЫХ СЕССИИ =====
    async function loadSessionInfo() {
        try {
            const response = await AppSec.apiFetch(`/api/history/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`);
            const data = await response.json();

            if (data.success) {
                const session = data.session;
                document.getElementById("session-company").textContent = session.company_name || "Без названия";

                const methodText = session.session_type === "photo_matching" ? "Через фото" : "Google Drive";
                document.getElementById("session-method").textContent = methodText;

                const matched = session.summary?.matched || 0;
                const total = session.summary?.total_employees || 0;
                document.getElementById("session-matched").textContent = `${matched} / ${total}`;

                // Обновляем статус загрузки
                updateUploadStatusBadge(session.upload_status);

                // ✅ НОВОЕ: Загружаем предыдущие результаты загрузки если есть
                if (session.upload_stats) {
                    showUploadResults(session.upload_stats);
                    updateProgress(session.upload_stats.uploaded, session.upload_stats.total);
                }

                if (session.upload_details && session.upload_details.length > 0) {
                    showUploadDetailsTable(session.upload_details);

                    // Меняем кнопку на "Повторная загрузка"
                    btnUpload.innerHTML = `
                        <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                        </svg>
                        <span>Повторная загрузка</span>
                    `;
                }
            }
        } catch (error) {
            console.error("Ошибка загрузки сессии:", error);
        }
    }

    function updateUploadStatusBadge(status) {
        const badge = document.getElementById("upload-status-badge");
        let html = '';

        switch (status) {
            case "uploaded":
                html = '<span class="px-3 py-1 rounded-full text-xs bg-green-100 text-green-800 font-bold">✅ Загружено</span>';
                break;
            case "uploading":
                html = '<span class="px-3 py-1 rounded-full text-xs bg-blue-100 text-blue-800 font-bold">🔄 Загружается...</span>';
                break;
            case "error":
                html = '<span class="px-3 py-1 rounded-full text-xs bg-red-100 text-red-800 font-bold">❌ Ошибка</span>';
                break;
            case "settings_saved":
                html = '<span class="px-3 py-1 rounded-full text-xs bg-yellow-100 text-yellow-800 font-bold">💾 Настройки сохранены</span>';
                break;
            default:
                html = '<span class="px-3 py-1 rounded-full text-xs bg-gray-100 text-gray-800">Не загружено</span>';
        }

        badge.innerHTML = html;
    }

    // ===== ЗАГРУЗКА СОХРАНЕННЫХ НАСТРОЕК =====
    async function loadSavedSettings() {
        try {
            const response = await AppSec.apiFetch(`/api/upload-settings/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`);
            const data = await response.json();

            if (data.success && data.settings) {
                const settings = data.settings;
                document.getElementById("input-host").value = settings.host || "";
                document.getElementById("input-username").value = settings.username || "";
                // Password is intentionally never stored or returned by the API.
                document.getElementById("input-filial-id").value = settings.filial_id || "";
                document.getElementById("input-project-code").value = settings.project_code || "vhr";
                document.getElementById("input-upload-route").value = settings.upload_route || "";

                document.getElementById("btn-upload-to-server").disabled = false;
                showMessage("Настройки загружены из предыдущего сохранения", "info");
            }
        } catch (_e) {}
    }

    // ===== СОХРАНЕНИЕ НАСТРОЕК =====
    const apiSettingsForm = document.getElementById("api-settings-form");
    apiSettingsForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        // Password is intentionally NOT included — it is never persisted on
        // the backend and must be re-typed for each upload.
        const settings = {
            host: document.getElementById("input-host").value.trim(),
            username: document.getElementById("input-username").value.trim(),
            filial_id: document.getElementById("input-filial-id").value.trim(),
            project_code: document.getElementById("input-project-code").value.trim() || "vhr",
            upload_route: document.getElementById("input-upload-route").value.trim() || null,
        };

        if (!settings.host || !settings.username || !settings.filial_id) {
            showMessage("Заполните все обязательные поля!", "error");
            return;
        }

        try {
            const response = await AppSec.apiFetch(
                `/api/upload-settings/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`,
                {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(settings),
                }
            );

            const data = await response.json();

            if (data.success) {
                showMessage("✅ Настройки сохранены (пароль вводится при каждой загрузке)", "success");
                updateUploadStatusBadge("settings_saved");
                document.getElementById("btn-upload-to-server").disabled = false;
            } else {
                showMessage("❌ Ошибка: " + AppSec.escapeHtml(data.error || ""), "error");
            }
        } catch (_e) {
            showMessage("❌ Ошибка сохранения", "error");
        }
    });

    function showMessage(text, type) {
        const messageEl = document.getElementById("save-message");
        messageEl.textContent = text;
        messageEl.className = "mt-4 p-4 rounded-lg text-sm font-semibold";

        if (type === "success") {
            messageEl.classList.add("bg-green-100", "text-green-800");
        } else if (type === "error") {
            messageEl.classList.add("bg-red-100", "text-red-800");
        } else {
            messageEl.classList.add("bg-blue-100", "text-blue-800");
        }

        messageEl.classList.remove("hidden");

        setTimeout(() => {
            messageEl.classList.add("hidden");
        }, 5000);
    }

    // ✅ ДОБАВЛЕНО: Кастомное модальное окно для подтверждения
    function showConfirmModal(message, onConfirm, showCancel = true) {
        const overlay = document.createElement("div");
        overlay.className = "fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center";
        overlay.style.animation = "fadeIn 0.2s ease-out";

        const modal = document.createElement("div");
        modal.className = "bg-white rounded-2xl shadow-2xl p-8 max-w-md w-full mx-4";
        modal.style.animation = "slideUp 0.3s ease-out";

        // ✅ Определяем иконку и текст на основе типа сообщения
        const isSuccess = message.includes("✅") || message.includes("успешно");
        const isError = message.includes("❌") || message.includes("Ошибка");
        const isWarning = message.includes("⚠️");

        let iconBg, iconTextColor, title, iconSvg;

        if (isSuccess) {
            // ✅ Зеленый для успеха
            iconBg = "bg-green-100";
            iconTextColor = "text-green-600";
            title = "Успешно!";
            iconSvg = `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>`;
        } else if (isWarning) {
            // ⚠️ Желтый для предупреждений
            iconBg = "bg-yellow-100";
            iconTextColor = "text-yellow-600";
            title = "Внимание";
            iconSvg = `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>`;
        } else if (isError) {
            // ❌ Красный для ошибок
            iconBg = "bg-red-100";
            iconTextColor = "text-red-600";
            title = "Ошибка";
            iconSvg = `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>`;
        } else {
            // 🔵 Синий для подтверждений
            iconBg = "bg-blue-100";
            iconTextColor = "text-blue-600";
            title = "Подтверждение загрузки";
            iconSvg = `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>`;
        }


        const cancelButton = showCancel
            ? `<button id="modal-cancel" class="px-6 py-3 bg-gray-200 hover:bg-gray-300 text-gray-800 rounded-lg font-semibold transition-all">
                    Отмена
                </button>`
            : '';

        const confirmButtonText = showCancel ? "Загрузить" : "Понятно";
        const confirmButtonClass = showCancel ? "bg-blue-600 hover:bg-blue-700" : "bg-gray-600 hover:bg-gray-700";

        modal.innerHTML = `
            <div class="text-center">
                <div class="mx-auto flex items-center justify-center h-16 w-16 rounded-full ${iconBg} mb-4">
                    <svg class="h-8 w-8 ${iconTextColor}" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        ${iconSvg}
                    </svg>
                </div>
                <h3 class="text-xl font-bold text-gray-900 mb-3">${AppSec.escapeHtml(String(title))}</h3>
                <p class="text-gray-600 mb-6 whitespace-pre-line">${AppSec.escapeHtml(String(message))}</p>
                <div class="flex space-x-3 justify-center">
                    ${cancelButton}
                    <button id="modal-confirm" class="px-6 py-3 ${confirmButtonClass} text-white rounded-lg font-semibold transition-all">
                        ${confirmButtonText}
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

        if (cancelBtn) {
            cancelBtn.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
                closeModal();
            };
        }

        overlay.onclick = (e) => {
            if (e.target === overlay && showCancel) {  // ✅ Закрытие по клику на overlay только если есть отмена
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

    // ✅ ДОБАВЛЕНО: Полноэкранная анимация загрузки
    function showFullScreenLoader(message = "Загрузка на сервер...") {
        const loader = document.createElement("div");
        loader.id = "fullscreen-upload-loader";
        loader.className = "fixed inset-0 bg-gray-900 bg-opacity-95 z-50 flex items-center justify-center";

        loader.innerHTML = `
            <div class="text-center">
                <!-- Анимация загрузки -->
                <div class="mb-8">
                    <div class="relative w-32 h-32 mx-auto">
                        <!-- Внешнее кольцо -->
                        <div class="absolute inset-0 border-8 border-blue-200 rounded-full"></div>
                        <!-- Вращающееся кольцо -->
                        <div class="absolute inset-0 border-8 border-transparent border-t-blue-500 rounded-full animate-spin"></div>
                        <!-- Иконка загрузки -->
                        <div class="absolute inset-0 flex items-center justify-center">
                            <svg class="w-16 h-16 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
                            </svg>
                        </div>
                    </div>
                </div>

                <!-- Текст статуса -->
                <h2 class="text-3xl font-bold text-white mb-4" id="upload-loader-title">${message}</h2>
                <p class="text-xl text-gray-300 mb-8" id="upload-loader-subtitle">Пожалуйста, подождите...</p>

                <!-- Прогресс бар -->
                <div class="max-w-md mx-auto mb-6">
                    <div class="bg-gray-700 rounded-full h-4 overflow-hidden shadow-lg">
                        <div id="upload-loader-progress" class="bg-gradient-to-r from-blue-500 to-blue-600 h-full transition-all duration-300 ease-out" style="width: 0%"></div>
                    </div>
                    <div class="flex justify-between mt-3 text-sm text-gray-400">
                        <span id="upload-loader-current">0</span>
                        <span id="upload-loader-total">0</span>
                    </div>
                </div>

                <!-- Статистика -->
                <div class="flex justify-center space-x-8 text-gray-300">
                    <div class="text-center">
                        <div class="text-2xl font-bold text-green-400" id="upload-loader-success">0</div>
                        <div class="text-sm">Обработано</div>
                    </div>
                    <div class="text-center">
                        <div class="text-2xl font-bold text-red-400" id="upload-loader-errors">0</div>
                        <div class="text-sm">Ошибки</div>
                    </div>
                </div>
            </div>
        `;

        document.body.appendChild(loader);
        document.body.style.overflow = 'hidden';
    }

    function updateFullScreenLoader(current, total, success, errors) {
        const percent = total > 0 ? Math.round((current / total) * 100) : 0;

        const progressBar = document.getElementById("upload-loader-progress");
        const currentEl = document.getElementById("upload-loader-current");
        const totalEl = document.getElementById("upload-loader-total");
        const successEl = document.getElementById("upload-loader-success");
        const errorsEl = document.getElementById("upload-loader-errors");
        const subtitle = document.getElementById("upload-loader-subtitle");

        if (progressBar) progressBar.style.width = `${percent}%`;
        if (currentEl) currentEl.textContent = `${current} / `;
        if (totalEl) totalEl.textContent = total;
        if (successEl) successEl.textContent = success || 0;
        if (errorsEl) errorsEl.textContent = errors || 0;
        if (subtitle) subtitle.textContent = `Загрузка фотографий... ${percent}%`;
    }

    function hideFullScreenLoader() {
        const loader = document.getElementById("fullscreen-upload-loader");
        if (loader) {
            loader.style.opacity = '0';
            loader.style.transition = 'opacity 0.3s ease-out';
            setTimeout(() => {
                loader.remove();
                document.body.style.overflow = '';
            }, 300);
        }
    }

    // ===== ЗАГРУЗКА НА СЕРВЕР =====
    const btnUpload = document.getElementById("btn-upload-to-server");
    btnUpload.addEventListener("click", async () => {
        // ✅ ИСПРАВЛЕНО: Кастомное модальное окно вместо confirm
        showConfirmModal(
            "Вы уверены что хотите загрузить фотографии на сервер?",
            async () => {
                // ✅ НОВОЕ: Показываем полноэкранную анимацию
                showFullScreenLoader("Загрузка на сервер...");

                // Блокируем кнопку
                btnUpload.disabled = true;

                updateUploadStatusBadge("uploading");

        // ✅ ДОБАВЛЕНО: Real-time обновление прогресса
                let uploadInProgress = true;
                const progressInterval = setInterval(async () => {
                    if (!uploadInProgress) {
                        clearInterval(progressInterval);
                        return;
                    }

                    try {
                        // silentAuthFail: a transient 401 here must NOT throw
                        // the user back to the login page mid-upload. The
                        // foreground POST will surface a real auth error.
                        const progressResponse = await AppSec.apiFetch(
                            `/api/upload-progress/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`,
                            { silentAuthFail: true }
                        );
                        if (progressResponse.ok) {
                            const progressData = await progressResponse.json();
                            if (progressData.current && progressData.total) {
                                // ✅ ИСПРАВЛЕНО: Показываем "обработано", не "загружено"
                                updateFullScreenLoader(
                                    progressData.current,
                                    progressData.total,
                                    progressData.current,  // Показываем текущий прогресс
                                    0  // Ошибки покажем в конце
                                );
                            }
                        }
                    } catch (err) {
                        console.log("Progress polling error:", err);
                    }
                }, 500); // Обновляем каждые 500мс

                const externalPassword = document.getElementById("input-password").value;
                if (!externalPassword) {
                    hideFullScreenLoader();
                    showConfirmModal("⚠️ Введите пароль внешнего сервера в форме настроек.", () => {}, false);
                    btnUpload.disabled = false;
                    return;
                }

                try {
                    const response = await AppSec.apiFetch(`/api/upload-to-server/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            password: externalPassword,
                            host: document.getElementById("input-host").value.trim(),
                            username: document.getElementById("input-username").value.trim(),
                            filial_id: document.getElementById("input-filial-id").value.trim(),
                            project_code: document.getElementById("input-project-code").value.trim() || null,
                            upload_route: document.getElementById("input-upload-route").value.trim() || null,
                        }),
                    });

                    uploadInProgress = false;
                    clearInterval(progressInterval);

                    // ✅ ИСПРАВЛЕНО: Проверка HTTP ошибок - показываем модальное окно
                    if (!response.ok) {
                        const errorText = await response.text();
                        hideFullScreenLoader();

                        showConfirmModal(
                            `❌ Ошибка сервера (HTTP ${response.status})\n\n${errorText}`,
                            () => {},
                            false  // Без кнопки отмены
                        );

                        updateUploadStatusBadge("error");
                        return;
                    }

                    const data = await response.json();

                    // ✅ ИСПРАВЛЕНО: Проверяем auth_error ПЕРВЫМ делом!
                    if (data.auth_error || (data.error && data.error.includes("401"))) {
                        hideFullScreenLoader();

                        // Показываем модальное окно с ошибкой авторизации
                        showConfirmModal(
                            "❌ Ошибка авторизации (HTTP 401)\n\n" +
                            "Неверный логин или пароль от сервера app.verifix.com.\n\n" +
                            "Проверьте настройки API сервера:\n" +
                            "• Username (логин от внешнего сервера)\n" +
                            "• Password (пароль от внешнего сервера)\n" +
                            "• Host (URL сервера)",
                            () => {
                                // При закрытии - фокус на поле username
                                document.getElementById("input-username").focus();
                            },
                            false  // Без кнопки отмены
                        );

                        updateUploadStatusBadge("error");
                        return;  // ✅ НЕ показываем таблицу результатов!
                    }

                    if (data.success) {
                        const stats = data.stats;

                        // ✅ ИСПРАВЛЕНО: Показываем правильную финальную статистику
                        const actualUploaded = stats.uploaded || 0;
                        const actualErrors = stats.errors || 0;

                        updateFullScreenLoader(stats.total, stats.total, actualUploaded, actualErrors);

                        // Небольшая задержка чтобы пользователь увидел 100%
                        await new Promise(resolve => setTimeout(resolve, 800));

                        // Скрываем полноэкранную анимацию
                        hideFullScreenLoader();

                        // Обновляем обычный прогресс (для истории)
                        updateProgress(actualUploaded, stats.total);

                        // Показываем результаты
                        showUploadResults(stats);

                        // ✅ НОВОЕ: Показываем детальную таблицу результатов
                        if (data.upload_details) {
                            showUploadDetailsTable(data.upload_details);
                        }

                        // ✅ НОВОЕ: Меняем кнопку на "Повторная загрузка"
                        btnUpload.innerHTML = `
                            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                            </svg>
                            <span>Повторная загрузка</span>
                        `;

                        updateUploadStatusBadge(data.upload_status);

                        // ✅ ИСПРАВЛЕНО: Показываем модальное окно вместо текста
                        if (actualErrors === 0) {
                            // 100% успех
                            showConfirmModal(
                                `✅ Загрузка завершена успешно!\n\nВсе ${stats.total} фотографий загружены на сервер.`,
                                () => {},
                                false  // Без кнопки отмены
                            );
                        } else if (actualUploaded === 0) {
                            // 100% ошибка
                            showConfirmModal(
                                `❌ Все загрузки завершились с ошибкой!\n\nОшибок: ${actualErrors}\n\nПроверьте настройки подключения и данные авторизации.`,
                                () => {},
                                false
                            );
                        } else {
                            // Частичный успех
                            showConfirmModal(
                                `⚠️ Загрузка завершена с ошибками\n\nУспешно загружено: ${actualUploaded}\nОшибок: ${actualErrors}\n\nПодробности в таблице ниже.`,
                                () => {},
                                false
                            );
                        }
                    } else {
                        hideFullScreenLoader();

                        // ✅ ИСПРАВЛЕНО: Показываем модальное окно вместо простого сообщения
                        showConfirmModal(
                            "❌ Ошибка загрузки\n\n" + data.error,
                            () => {},
                            false  // Без кнопки отмены
                        );

                        updateUploadStatusBadge("error");
                    }
                } catch (error) {
                    uploadInProgress = false;
                    clearInterval(progressInterval);
                    hideFullScreenLoader();

                    // ✅ ИСПРАВЛЕНО: Показываем модальное окно для ошибок сети
                    showConfirmModal(
                        "❌ Ошибка сети\n\n" + error.message,
                        () => {},
                        false  // Без кнопки отмены
                    );

                    updateUploadStatusBadge("error");
                } finally {
                    // Разблокируем кнопку
                    btnUpload.disabled = false;
                }
            }
        );
    });

    function updateProgress(current, total) {
        const percent = total > 0 ? Math.round((current / total) * 100) : 0;

        document.getElementById("progress-current").textContent = current;
        document.getElementById("progress-total").textContent = total;
        document.getElementById("progress-percent").textContent = percent + "%";
        document.getElementById("progress-bar").style.width = percent + "%";
    }

    function showUploadResults(stats) {
        const resultsSection = document.getElementById("upload-results-section");
        resultsSection.classList.remove("hidden");

        document.getElementById("result-total").textContent = stats.total || 0;
        document.getElementById("result-uploaded").textContent = stats.uploaded || 0;
        document.getElementById("result-skipped").textContent = stats.skipped || 0;
        document.getElementById("result-errors").textContent = stats.errors || 0;

        // Показываем детали ошибок если есть
        if (stats.errors > 0 && stats.error_details && stats.error_details.length > 0) {
            const errorDetails = document.getElementById("error-details");
            const errorList = document.getElementById("error-list");

            errorDetails.classList.remove("hidden");
            errorList.innerHTML = "";

            stats.error_details.forEach(err => {
                const errDiv = document.createElement("div");
                errDiv.className = "bg-red-50 p-3 rounded-lg text-sm";
                const E = AppSec.escapeHtml;
                errDiv.innerHTML = `
                    <div class="font-semibold text-red-800">${E(err.employee_id)} - ${E(err.fio)}</div>
                    <div class="text-red-600">${E(err.error)}</div>
                `;
                errorList.appendChild(errDiv);
            });
        }
    }

    // ===== CSS ДЛЯ СПИННЕРА И МОДАЛЬНОГО ОКНА =====
    const style = document.createElement('style');
    style.textContent = `
        .spinner-small {
            border: 3px solid #ffffff40;
            border-top: 3px solid #ffffff;
            border-radius: 50%;
            width: 20px;
            height: 20px;
            animation: spin 1s linear infinite;
        }
        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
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
    `;
    document.head.appendChild(style);

    // ===== ГЛАЗИК ДЛЯ ПАРОЛЯ =====
    const togglePassword = document.getElementById("toggle-password");
    const passwordInput = document.getElementById("input-password");
    const eyeIcon = document.getElementById("eye-icon");

    togglePassword.addEventListener("click", () => {
        const type = passwordInput.type === "password" ? "text" : "password";
        passwordInput.type = type;

        // Меняем иконку
        if (type === "text") {
            eyeIcon.innerHTML = `
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
            `;
        } else {
            eyeIcon.innerHTML = `
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
            `;
        }
    });

    // ===== ТАБЛИЦА РЕЗУЛЬТАТОВ ЗАГРУЗКИ =====
    let uploadDetailsData = [];  // Все результаты
    let filteredData = [];        // Отфильтрованные результаты
    let currentPage = 1;
    let pageSize = 10;

    function renderUploadDetailsTable() {
        const tbody = document.getElementById("upload-details-tbody");
        const start = (currentPage - 1) * pageSize;
        const end = start + pageSize;
        const pageData = filteredData.slice(start, end);

        tbody.innerHTML = "";

        const E = AppSec.escapeHtml;
        pageData.forEach((row, index) => {
            const tr = document.createElement("tr");
            tr.className = "hover:bg-gray-50";

            const statusBadge = row.status === "uploaded"
                ? `<span class="px-3 py-1 rounded-full text-xs bg-green-100 text-green-800 font-semibold">✓ Загружено</span>`
                : `<span class="px-3 py-1 rounded-full text-xs bg-red-100 text-red-800 font-semibold">✗ Ошибка</span>`;

            tr.innerHTML = `
                <td class="px-4 py-3 text-sm text-gray-600">${start + index + 1}</td>
                <td class="px-4 py-3 text-sm font-medium text-gray-800">${E(row.fio) || "—"}</td>
                <td class="px-4 py-3 text-sm text-gray-600">${E(row.employee_id) || "—"}</td>
                <td class="px-4 py-3 text-sm text-gray-600">${E(row.pin) || "—"}</td>
                <td class="px-4 py-3">${statusBadge}</td>
            `;

            tbody.appendChild(tr);
        });

        updatePaginationInfo();
        renderPagination();
    }

    function updatePaginationInfo() {
        const start = filteredData.length === 0 ? 0 : (currentPage - 1) * pageSize + 1;
        const end = Math.min(currentPage * pageSize, filteredData.length);

        document.getElementById("table-showing-start").textContent = start;
        document.getElementById("table-showing-end").textContent = end;
        document.getElementById("table-total").textContent = filteredData.length;
    }

    function renderPagination() {
        const totalPages = Math.ceil(filteredData.length / pageSize);
        const paginationControls = document.getElementById("pagination-controls");
        paginationControls.innerHTML = "";

        if (totalPages <= 1) return;

        // Кнопка "Предыдущая"
        const prevBtn = document.createElement("button");
        prevBtn.textContent = "←";
        prevBtn.className = `px-3 py-1 rounded border ${currentPage === 1 ? 'bg-gray-100 text-gray-400 cursor-not-allowed' : 'bg-white text-gray-700 hover:bg-gray-50'}`;
        prevBtn.disabled = currentPage === 1;
        prevBtn.onclick = () => {
            if (currentPage > 1) {
                currentPage--;
                renderUploadDetailsTable();
            }
        };
        paginationControls.appendChild(prevBtn);

        // Номера страниц
        for (let i = 1; i <= Math.min(totalPages, 5); i++) {
            const pageBtn = document.createElement("button");
            pageBtn.textContent = i;
            pageBtn.className = `px-3 py-1 rounded border ${i === currentPage ? 'bg-indigo-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`;
            pageBtn.onclick = () => {
                currentPage = i;
                renderUploadDetailsTable();
            };
            paginationControls.appendChild(pageBtn);
        }

        // Кнопка "Следующая"
        const nextBtn = document.createElement("button");
        nextBtn.textContent = "→";
        nextBtn.className = `px-3 py-1 rounded border ${currentPage === totalPages ? 'bg-gray-100 text-gray-400 cursor-not-allowed' : 'bg-white text-gray-700 hover:bg-gray-50'}`;
        nextBtn.disabled = currentPage === totalPages;
        nextBtn.onclick = () => {
            if (currentPage < totalPages) {
                currentPage++;
                renderUploadDetailsTable();
            }
        };
        paginationControls.appendChild(nextBtn);
    }

    function applyFilters() {
        const searchTerm = document.getElementById("table-search").value.toLowerCase();
        const statusFilter = document.getElementById("table-filter-status").value;

        filteredData = uploadDetailsData.filter(row => {
            const matchesSearch = !searchTerm ||
                (row.fio && row.fio.toLowerCase().includes(searchTerm)) ||
                (row.employee_id && row.employee_id.toString().includes(searchTerm)) ||
                (row.pin && row.pin.toString().includes(searchTerm));

            const matchesStatus = statusFilter === "all" || row.status === statusFilter;

            return matchesSearch && matchesStatus;
        });

        currentPage = 1;
        renderUploadDetailsTable();
    }

    // Обработчики фильтрации
    document.getElementById("table-search").addEventListener("input", applyFilters);
    document.getElementById("table-filter-status").addEventListener("change", applyFilters);
    document.getElementById("table-page-size").addEventListener("change", (e) => {
        pageSize = parseInt(e.target.value);
        currentPage = 1;
        renderUploadDetailsTable();
    });

    // Скачивание Excel
    document.getElementById("btn-download-excel").addEventListener("click", async () => {
        try {
            const response = await AppSec.apiFetch(`/api/download-upload-results/${encodeURIComponent(username)}/${encodeURIComponent(sessionId)}`);
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `upload_results_${sessionId}.xlsx`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
            showMessage("✅ Excel файл загружен!", "success");
        } catch (error) {
            showMessage("❌ Ошибка загрузки Excel: " + error.message, "error");
        }
    });

    // Функция для отображения детальных результатов
    function showUploadDetailsTable(details) {
        uploadDetailsData = details || [];
        filteredData = [...uploadDetailsData];
        currentPage = 1;

        if (uploadDetailsData.length > 0) {
            document.getElementById("upload-details-table-section").classList.remove("hidden");
            renderUploadDetailsTable();
        }
    }

    // ===== ИНИЦИАЛИЗАЦИЯ =====
    loadSessionInfo();
    loadSavedSettings();
});