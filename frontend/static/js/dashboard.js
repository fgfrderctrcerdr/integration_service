// dashboard.js — auth lives in an httpOnly cookie. We only cache the username
// for UI purposes; AppSec.apiFetch handles credentialed requests and 401
// redirects.

document.addEventListener("DOMContentLoaded", () => {
    const username = AppSec.getCurrentUsername();
    if (!username) {
        window.location.href = "/";
        return;
    }

    if (typeof TEXTS === 'undefined') {
        console.error("❌ TEXTS не загружен!");
        alert("Ошибка: Не загружены текстовые ресурсы. Обновите страницу.");
        return;
    }

    console.log("🚀 Dashboard script starting...");

    function setCurrentUserName() {
        const currentUserElement = document.getElementById("current-user");
        if (currentUserElement) {
            currentUserElement.textContent = username;
            console.log("✅ Установлено имя пользователя:", username);
        }
    }

    setCurrentUserName();

    const photoInput = document.createElement("input");
    photoInput.type = "file";
    photoInput.accept = "image/*,.zip,application/zip,application/x-zip-compressed";
    photoInput.multiple = true;
    photoInput.style.display = "none";
    document.body.appendChild(photoInput);

    function isAcceptablePhotoFile(file) {
        if (!file) return false;
        if (file.type && file.type.startsWith("image/")) return true;
        if (file.type === "application/zip" || file.type === "application/x-zip-compressed") return true;
        const lower = (file.name || "").toLowerCase();
        return lower.endsWith(".zip");
    }

    const excelInput = document.createElement("input");
    excelInput.type = "file";
    excelInput.accept = ".xls,.xlsx";
    excelInput.style.display = "none";
    document.body.appendChild(excelInput);

    const photoZone = document.getElementById("photo-drop-zone");
    const excelZone = document.getElementById("excel-drop-zone");
    const photoNames = document.getElementById("photo-names");
    const excelName = document.getElementById("excel-name");
    const runBtn = document.getElementById("run-matching-btn");

    const methodSelect = document.getElementById("matching-method");
    const matchingCurrent = document.getElementById("matching-current");
    const matchingGoogle = document.getElementById("matching-google");

    const googleLinksDrop = document.getElementById("google-links-drop");
    const googleLinksName = document.getElementById("google-links-name");
    const googleExcelDrop = document.getElementById("google-excel-drop");
    const googleExcelName = document.getElementById("google-excel-name");
    const runGoogleBtn = document.getElementById("run-google-matching-btn");

    const menuToggle = document.getElementById("menu-toggle");
    const sidebar = document.getElementById("sidebar");
    const menuOverlay = document.getElementById("menu-overlay");
    const menuIcon = document.getElementById("menu-icon");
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
        if (menuIcon) menuIcon.style.transform = "rotate(90deg)";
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
        if (menuIcon) menuIcon.style.transform = "rotate(0deg)";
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

    const errorModal = document.getElementById("error-modal");
    const errorModalContent = document.getElementById("error-modal-content");
    const errorModalMessage = document.getElementById("error-modal-message");
    const errorModalDetails = document.getElementById("error-modal-details");
    const errorModalDetailsContent = document.getElementById("error-modal-details-content");
    const errorModalClose = document.getElementById("error-modal-close");
    const errorModalOk = document.getElementById("error-modal-ok");

    const successModal = document.getElementById("success-modal");
    const successModalContent = document.getElementById("success-modal-content");
    const successModalMessage = document.getElementById("success-modal-message");
    const successModalClose = document.getElementById("success-modal-close");
    const successModalOk = document.getElementById("success-modal-ok");

    function showErrorModal(message, details = null) {
        errorModalMessage.textContent = message;
        if (details) {
            errorModalDetails.classList.remove("hidden");
            errorModalDetailsContent.textContent = details;
        } else {
            errorModalDetails.classList.add("hidden");
        }
        errorModal.classList.remove("hidden");
        setTimeout(() => {
            errorModalContent.classList.add("modal-show");
            errorModalContent.classList.remove("scale-95", "opacity-0");
        }, 10);
    }

    function hideErrorModal() {
        errorModalContent.classList.add("scale-95", "opacity-0");
        errorModalContent.classList.remove("modal-show");
        setTimeout(() => errorModal.classList.add("hidden"), 300);
    }

    function showSuccessModal(message) {
        successModalMessage.textContent = message;
        successModal.classList.remove("hidden");
        setTimeout(() => {
            successModalContent.classList.add("modal-show");
            successModalContent.classList.remove("scale-95", "opacity-0");
        }, 10);
    }

    function hideSuccessModal() {
        successModalContent.classList.add("scale-95", "opacity-0");
        successModalContent.classList.remove("modal-show");
        setTimeout(() => successModal.classList.add("hidden"), 300);
    }

    if (errorModalClose) errorModalClose.addEventListener("click", hideErrorModal);
    if (errorModalOk) errorModalOk.addEventListener("click", hideErrorModal);
    if (successModalClose) successModalClose.addEventListener("click", hideSuccessModal);
    if (successModalOk) successModalOk.addEventListener("click", hideSuccessModal);

    errorModal.addEventListener("click", (e) => {
        if (e.target === errorModal) hideErrorModal();
    });
    successModal.addEventListener("click", (e) => {
        if (e.target === successModal) hideSuccessModal();
    });

    const confirmModal = document.getElementById("confirm-modal");
    const confirmModalContent = document.getElementById("confirm-modal-content");
    const confirmModalMessage = document.getElementById("confirm-modal-message");
    const confirmModalClose = document.getElementById("confirm-modal-close");
    const confirmModalCancel = document.getElementById("confirm-modal-cancel");
    const confirmModalOk = document.getElementById("confirm-modal-ok");

    let confirmResolve = null;

    function showConfirmModal(message) {
        return new Promise((resolve) => {
            confirmResolve = resolve;
            confirmModalMessage.textContent = message;
            confirmModal.classList.remove("hidden");
            setTimeout(() => {
                confirmModalContent.classList.add("modal-show");
                confirmModalContent.classList.remove("scale-95", "opacity-0");
            }, 10);
        });
    }

    function hideConfirmModal(result) {
        confirmModalContent.classList.add("scale-95", "opacity-0");
        confirmModalContent.classList.remove("modal-show");
        setTimeout(() => {
            confirmModal.classList.add("hidden");
            if (confirmResolve) {
                confirmResolve(result);
                confirmResolve = null;
            }
        }, 300);
    }

    if (confirmModalClose) confirmModalClose.addEventListener("click", () => hideConfirmModal(false));
    if (confirmModalCancel) confirmModalCancel.addEventListener("click", () => hideConfirmModal(false));
    if (confirmModalOk) confirmModalOk.addEventListener("click", () => hideConfirmModal(true));

    confirmModal.addEventListener("click", (e) => {
        if (e.target === confirmModal) hideConfirmModal(false);
    });

    const helpModal = document.getElementById("help-modal");
    const helpModalContent = document.getElementById("help-modal-content");
    const btnOpenHelp = document.getElementById("btn-open-help");
    const btnCloseHelp = document.getElementById("btn-close-help");
    const btnCloseHelpFooter = document.getElementById("btn-close-help-footer");
    const btnDownloadHelpPdf = document.getElementById("btn-download-help-pdf");

    function openHelpModal() {
        console.log("📖 Открытие инструкции...");
        helpModal.classList.remove("hidden");
        loadHelpContent();
    }

    function closeHelpModal() {
        helpModal.classList.add("hidden");
    }

    async function loadHelpContent() {
        try {
            helpModalContent.innerHTML = `
                <div class="flex items-center justify-center py-12">
                    <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
                    <span class="ml-3 text-gray-600">Загрузка инструкции...</span>
                </div>
            `;

            // Серверный рендер Markdown → HTML (читаемо: заголовки, списки, таблицы).
            const response = await fetch('/api/instruction-html?doc=dashboard');

            if (!response.ok) {
                throw new Error('Не удалось загрузить инструкцию');
            }

            const htmlContent = await response.text();
            helpModalContent.innerHTML = '<div class="help-content">' + htmlContent + '</div>';
            helpModalContent.scrollTop = 0;

            console.log("✅ Инструкция загружена");

        } catch (error) {
            console.error("❌ Ошибка загрузки инструкции:", error);
            helpModalContent.innerHTML = `
                <div class="text-center py-12">
                    <svg class="w-16 h-16 mx-auto text-red-500 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                    </svg>
                    <p class="text-gray-700 mb-2">Не удалось загрузить инструкцию</p>
                    <p class="text-gray-500 text-sm">${error.message}</p>
                    <button onclick="location.reload()" class="mt-4 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">
                        Обновить страницу
                    </button>
                </div>
            `;
        }
    }

    async function downloadHelpPDF() {
        console.log("📥 Скачивание PDF...");
        btnDownloadHelpPdf.disabled = true;
        const originalHTML = btnDownloadHelpPdf.innerHTML;
        btnDownloadHelpPdf.innerHTML = `
            <svg class="w-5 h-5 animate-spin" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
            </svg>
            <span>Генерация PDF...</span>
        `;

        try {
            // Настоящий PDF (сервер генерит из инструкции, кириллица DejaVu).
            const response = await fetch('/api/download-instruction-pdf');
            if (!response.ok) throw new Error('HTTP ' + response.status);
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'Инструкция_Сопоставление_фотографий.pdf';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
            console.log("✅ PDF скачан");
        } catch (error) {
            console.error("❌ Ошибка скачивания:", error);
            showErrorModal("Не удалось скачать инструкцию: " + error.message);
        } finally {
            btnDownloadHelpPdf.disabled = false;
            btnDownloadHelpPdf.innerHTML = originalHTML;
        }
    }

    if (btnOpenHelp) {
        btnOpenHelp.addEventListener("click", openHelpModal);
        console.log("✅ Кнопка 'Инструкция' подключена");
    }
    if (btnCloseHelp) btnCloseHelp.addEventListener("click", closeHelpModal);
    if (btnCloseHelpFooter) btnCloseHelpFooter.addEventListener("click", closeHelpModal);
    if (btnDownloadHelpPdf) btnDownloadHelpPdf.addEventListener("click", downloadHelpPDF);
    if (helpModal) {
        helpModal.addEventListener("click", (e) => {
            if (e.target === helpModal) closeHelpModal();
        });
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            hideErrorModal();
            hideSuccessModal();
            hideConfirmModal(false);
            closeHelpModal();
        }
    });

    const fullscreenOverlay = document.getElementById("fullscreen-wave-overlay");
    const fullscreenTitle = document.getElementById("fullscreen-title");
    const fullscreenSubtitle = document.getElementById("fullscreen-subtitle");
    const successIcon = document.getElementById("success-icon");
    const loadingSpinner = document.getElementById("loading-spinner");
    const particlesContainer = document.getElementById("particles-container");

    function createParticles() {
        particlesContainer.innerHTML = "";
        for (let i = 0; i < 20; i++) {
            const particle = document.createElement("div");
            particle.className = "particle";
            particle.style.left = Math.random() * 100 + "%";
            particle.style.top = Math.random() * 100 + "%";
            particle.style.animationDelay = Math.random() * 6 + "s";
            particle.style.animationDuration = (4 + Math.random() * 4) + "s";
            particlesContainer.appendChild(particle);
        }
    }

    function showFullscreenOverlay(title, subtitle) {
        createParticles();
        fullscreenTitle.textContent = title;
        fullscreenSubtitle.textContent = subtitle;
        successIcon.classList.add("hidden");
        loadingSpinner.classList.remove("hidden");
        fullscreenOverlay.classList.remove("hidden");
        fullscreenOverlay.classList.add("active");
    }

    function showSuccess(title, subtitle) {
        fullscreenTitle.textContent = title;
        fullscreenSubtitle.textContent = subtitle;
        loadingSpinner.classList.add("hidden");
        successIcon.classList.remove("hidden");
    }

    function hideFullscreenOverlay(delay = 2000) {
        setTimeout(() => {
            fullscreenOverlay.classList.remove("active");
            setTimeout(() => fullscreenOverlay.classList.add("hidden"), 500);
        }, delay);
    }

    let photoFiles = [];
    let excelFile = null;
    let googleLinksFile = null;
    let googleExcelFile = null;
    let currentMethod = "current";
    let currentSessionId = null;

    let allResults = [];
    let currentPagePhoto = 1;
    let pageSizePhoto = 10;
    let currentPageGoogle = 1;
    let pageSizeGoogle = 10;

    function showPhotoNames() {
        photoNames.innerHTML = "";
        const zipCount = photoFiles.filter((f) => /\.zip$/i.test(f.name)).length;
        const imgCount = photoFiles.length - zipCount;

        if (zipCount > 0) {
            const summary = document.createElement("div");
            summary.className = "font-semibold";
            const parts = [];
            if (imgCount > 0) parts.push(`${imgCount} фото`);
            if (zipCount > 0) parts.push(`${zipCount} ZIP`);
            summary.textContent = parts.join(" + ") + " — будут распакованы на сервере";
            photoNames.appendChild(summary);
        }

        photoFiles.slice(0, 3).forEach((f) => {
            const div = document.createElement("div");
            div.textContent = f.name;
            photoNames.appendChild(div);
        });
        if (photoFiles.length > 3) {
            const more = document.createElement("div");
            more.textContent = `+ ещё ${photoFiles.length - 3}`;
            more.className = "text-gray-500";
            photoNames.appendChild(more);
        }
    }

    function updateButton() {
        if (photoFiles.length > 0 && excelFile) {
            runBtn.disabled = false;
        } else {
            runBtn.disabled = true;
        }
    }

    function updateGoogleButton() {
        if (googleLinksFile && googleExcelFile) {
            runGoogleBtn.disabled = false;
        } else {
            runGoogleBtn.disabled = true;
        }
    }

    function clearCurrentMethod() {
        photoFiles = [];
        excelFile = null;
        photoNames.innerHTML = "";
        excelName.textContent = "";
        excelName.classList.add("hidden");
        updateButton();
    }

    function clearGoogleMethod() {
        googleLinksFile = null;
        googleExcelFile = null;
        googleLinksName.textContent = "";
        googleLinksName.classList.add("hidden");
        googleExcelName.textContent = "";
        googleExcelName.classList.add("hidden");
        updateGoogleButton();
    }

    function hasCurrentFiles() {
        return photoFiles.length > 0 || excelFile !== null;
    }

    function hasGoogleFiles() {
        return googleLinksFile !== null || googleExcelFile !== null;
    }

    function clearResults() {
        document.getElementById("summary-section").classList.add("hidden");
        document.getElementById("results-photo").classList.add("hidden");
        document.getElementById("results-google").classList.add("hidden");
        const downloadButtons = document.getElementById("download-buttons");
        if (downloadButtons) downloadButtons.classList.add("hidden");
        allResults = [];
        currentSessionId = null;
        currentPagePhoto = 1;
        currentPageGoogle = 1;
    }

    async function switchMethod(newMethod) {
        if (currentMethod === "current" && hasCurrentFiles() && newMethod === "google") {
            const confirmed = await showConfirmModal("Вы загрузили файлы для метода 'Через фото'.\n\nПри смене на 'Через Google Drive' все загруженные файлы будут удалены.\n\nПродолжить?");
            if (!confirmed) {
                methodSelect.value = currentMethod;
                return;
            }
            clearCurrentMethod();
            clearResults();
        } else if (currentMethod === "google" && hasGoogleFiles() && newMethod === "current") {
            const confirmed = await showConfirmModal("Вы загрузили файлы для метода 'Через Google Drive'.\n\nПри смене на 'Через фото' все загруженные файлы будут удалены.\n\nПродолжить?");
            if (!confirmed) {
                methodSelect.value = currentMethod;
                return;
            }
            clearGoogleMethod();
            clearResults();
        }

        currentMethod = newMethod;
        if (newMethod === "current") {
            matchingCurrent.classList.remove("hidden");
            matchingGoogle.classList.add("hidden");
        } else {
            matchingCurrent.classList.add("hidden");
            matchingGoogle.classList.remove("hidden");
        }
    }

    function displaySummary(summary, method) {
        const summarySection = document.getElementById("summary-section");
        summarySection.classList.remove("hidden");

        const totalPhotosLabel = document.getElementById("total-photos-label");
        const totalPhotos = document.getElementById("total-photos");

        if (method === "google") {
            totalPhotosLabel.textContent = "Всего ссылок";
            totalPhotos.textContent = summary.total_links || 0;
        } else {
            totalPhotosLabel.textContent = "Всего фото";
            totalPhotos.textContent = summary.total_photos || 0;
        }

        document.getElementById("total-employees").textContent = summary.total_employees || 0;
        document.getElementById("matched-count").textContent = summary.matched || 0;
        document.getElementById("not-found-count").textContent = summary.not_found || 0;
        document.getElementById("error-count").textContent = summary.errors || 0;
        document.getElementById("avg-match-percent").textContent = (summary.avg_match_percent || 0).toFixed(1) + "%";

        const downloadButtons = document.getElementById("download-buttons");
        if (downloadButtons) downloadButtons.classList.remove("hidden");
    }

    function displayResults(method) {
        if (method === "current") {
            document.getElementById("results-photo").classList.remove("hidden");
            document.getElementById("results-google").classList.add("hidden");
            renderResultsPagePhoto();
        } else {
            document.getElementById("results-photo").classList.add("hidden");
            document.getElementById("results-google").classList.remove("hidden");
            renderResultsPageGoogle();
        }
    }

    function renderResultsPagePhoto() {
        const tbody = document.getElementById("results-body-photo");
        const statusFilter = document.getElementById("status-filter-photo").value;
        const searchEl = document.getElementById("search-photo");
        const search = (searchEl ? searchEl.value : "").trim().toLowerCase();
        const pageSize = parseInt(document.getElementById("page-size-photo").value);

        let filtered = allResults;
        if (statusFilter !== "all") {
            filtered = filtered.filter(item => item.status === statusFilter);
        }
        if (search) {
            filtered = filtered.filter((item) => {
                const haystack = [item.fio_excel, item.file_photo, item.employee_id]
                    .filter(Boolean)
                    .join(" ")
                    .toLowerCase();
                return haystack.includes(search);
            });
        }

        const start = (currentPagePhoto - 1) * pageSize;
        const end = start + pageSize;
        const pageData = filtered.slice(start, end);

        tbody.innerHTML = "";

        if (pageData.length === 0) {
            tbody.innerHTML = `<tr><td colspan="6" class="text-center py-4 text-gray-500">Нет данных для отображения</td></tr>`;
            return;
        }

        pageData.forEach(item => {
            const row = document.createElement("tr");
            row.className = "border-b hover:bg-gray-50";

            const statusBadge = getStatusBadge(item.status);
            const percentColor = getPercentColor(item.match_percent || 0);
            const E = AppSec.escapeHtml;

            const actionHTML = item.action
                ? `<button data-photo="${E(item.action)}" class="view-photo-btn bg-blue-500 hover:bg-blue-600 text-white px-3 py-1 rounded text-sm">Просмотр</button>`
                : '-';

            row.innerHTML = `
                <td class="px-6 py-4">${E(item.employee_id) || "-"}</td>
                <td class="px-6 py-4">${E(item.fio_excel) || "-"}</td>
                <td class="px-6 py-4">${E(item.file_photo) || "-"}</td>
                <td class="px-6 py-4 text-center"><span class="font-semibold ${percentColor}">${(item.match_percent || 0).toFixed(1)}%</span></td>
                <td class="px-6 py-4 text-center">${statusBadge}</td>
                <td class="px-6 py-4 text-center">${actionHTML}</td>
            `;

            const btn = row.querySelector(".view-photo-btn");
            if (btn) btn.addEventListener("click", () => window.viewLocalPhoto(btn.dataset.photo));

            tbody.appendChild(row);
        });

        updatePaginationPhoto(filtered.length, pageSize);
    }

    function renderResultsPageGoogle() {
        const tbody = document.getElementById("results-body-google");
        const statusFilter = document.getElementById("status-filter-google").value;
        const searchEl = document.getElementById("search-google");
        const search = (searchEl ? searchEl.value : "").trim().toLowerCase();
        const pageSize = parseInt(document.getElementById("page-size-google").value);

        let filtered = allResults;
        if (statusFilter !== "all") {
            filtered = filtered.filter(item => item.status === statusFilter);
        }
        if (search) {
            filtered = filtered.filter((item) => {
                const haystack = [item.fio_excel, item.fio_system, item.employee_id]
                    .filter(Boolean)
                    .join(" ")
                    .toLowerCase();
                return haystack.includes(search);
            });
        }

        const start = (currentPageGoogle - 1) * pageSize;
        const end = start + pageSize;
        const pageData = filtered.slice(start, end);

        tbody.innerHTML = "";

        if (pageData.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center py-4 text-gray-500">Нет данных для отображения</td></tr>`;
            return;
        }

        pageData.forEach(item => {
            const row = document.createElement("tr");
            row.className = "border-b hover:bg-gray-50";

            const statusBadge = getStatusBadge(item.status);
            const percentColor = getPercentColor(item.match_percent || 0);
            const E = AppSec.escapeHtml;

            const photoLinkHTML = (item.photo_link && AppSec.isHttpUrl(item.photo_link))
                ? `<a href="${E(item.photo_link)}" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:text-blue-800 underline">Открыть</a>`
                : '-';

            const actionHTML = item.action
                ? `<button data-photo="${E(item.action)}" class="view-photo-btn bg-blue-500 hover:bg-blue-600 text-white px-3 py-1 rounded text-sm">Просмотр</button>`
                : '-';

            row.innerHTML = `
                <td class="px-6 py-4">${E(item.employee_id) || "-"}</td>
                <td class="px-6 py-4">${E(item.fio_excel) || "-"}</td>
                <td class="px-6 py-4">${E(item.fio_system) || "-"}</td>
                <td class="px-6 py-4 text-center">${photoLinkHTML}</td>
                <td class="px-6 py-4 text-center"><span class="font-semibold ${percentColor}">${(item.match_percent || 0).toFixed(1)}%</span></td>
                <td class="px-6 py-4 text-center">${statusBadge}</td>
                <td class="px-6 py-4 text-center">${actionHTML}</td>
            `;

            const btn = row.querySelector(".view-photo-btn");
            if (btn) btn.addEventListener("click", () => window.viewLocalPhoto(btn.dataset.photo));

            tbody.appendChild(row);
        });

        updatePaginationGoogle(filtered.length, pageSize);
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

    function updatePaginationPhoto(totalFiltered, pageSize) {
        const totalPages = Math.ceil(totalFiltered / pageSize);
        const start = (currentPagePhoto - 1) * pageSize + 1;
        const end = Math.min(currentPagePhoto * pageSize, totalFiltered);

        document.getElementById("showing-range-photo").textContent = `${start}-${end}`;
        document.getElementById("total-results-photo").textContent = totalFiltered;
        document.getElementById("page-info-photo").textContent = `Стр ${currentPagePhoto} из ${totalPages}`;

        const prevBtn = document.getElementById("prev-page-photo");
        const nextBtn = document.getElementById("next-page-photo");

        prevBtn.disabled = currentPagePhoto === 1;
        nextBtn.disabled = currentPagePhoto >= totalPages;
    }

    function updatePaginationGoogle(totalFiltered, pageSize) {
        const totalPages = Math.ceil(totalFiltered / pageSize);
        const start = (currentPageGoogle - 1) * pageSize + 1;
        const end = Math.min(currentPageGoogle * pageSize, totalFiltered);

        document.getElementById("showing-range-google").textContent = `${start}-${end}`;
        document.getElementById("total-results-google").textContent = totalFiltered;
        document.getElementById("page-info-google").textContent = `Стр ${currentPageGoogle} из ${totalPages}`;

        const prevBtn = document.getElementById("prev-page-google");
        const nextBtn = document.getElementById("next-page-google");

        prevBtn.disabled = currentPageGoogle === 1;
        nextBtn.disabled = currentPageGoogle >= totalPages;
    }

    // Cookie-based auth: the JWT cookie travels with same-origin GET requests,
    // including window.open. The backend now requires `session` so it can
    // look up the photo blob in the DB.
    window.viewLocalPhoto = function(photoPath, sessionId) {
        if (typeof photoPath !== "string" || !photoPath) return;
        sessionId = sessionId || currentSessionId;
        if (!sessionId) return;
        const url = `/api/photo?path=${encodeURIComponent(photoPath)}&session=${encodeURIComponent(sessionId)}`;
        window.open(url, "_blank", "noopener,noreferrer");
    };

    window.downloadResults = function() {
        if (!currentSessionId) {
            showErrorModal("Session ID не найден");
            return;
        }
        const link = document.createElement('a');
        link.href = `/api/download-results/${currentSessionId}`;
        link.download = `results_${currentSessionId}.xlsx`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    };

    window.downloadPhotos = function() {
        if (!currentSessionId) {
            showErrorModal("Session ID не найден");
            return;
        }
        const link = document.createElement('a');
        link.href = `/api/download-photos/${currentSessionId}`;
        link.download = `photos_${currentSessionId}.zip`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    };

    photoZone.addEventListener("click", () => photoInput.click());
    photoZone.addEventListener("dragover", e => {
        e.preventDefault();
        photoZone.classList.add("border-blue-500");
    });
    photoZone.addEventListener("dragleave", () => photoZone.classList.remove("border-blue-500"));
    photoZone.addEventListener("drop", (e) => {
        e.preventDefault();
        photoZone.classList.remove("border-blue-500");
        [...e.dataTransfer.files].forEach((f) => {
            if (isAcceptablePhotoFile(f)) photoFiles.push(f);
        });
        showPhotoNames();
        updateButton();
    });

    photoInput.addEventListener("change", (e) => {
        [...e.target.files].forEach((f) => {
            if (isAcceptablePhotoFile(f)) photoFiles.push(f);
        });
        showPhotoNames();
        updateButton();
    });

    excelZone.addEventListener("click", () => excelInput.click());
    excelZone.addEventListener("dragover", e => {
        e.preventDefault();
        excelZone.classList.add("border-green-500");
    });
    excelZone.addEventListener("dragleave", () => excelZone.classList.remove("border-green-500"));
    excelZone.addEventListener("drop", e => {
        e.preventDefault();
        excelZone.classList.remove("border-green-500");
        const f = e.dataTransfer.files[0];
        if (f && (f.name.endsWith(".xlsx") || f.name.endsWith(".xls"))) {
            excelFile = f;
            excelName.textContent = f.name;
            excelName.classList.remove("hidden");
            updateButton();
        }
    });

    excelInput.addEventListener("change", e => {
        excelFile = e.target.files[0];
        if (excelFile) {
            excelName.textContent = excelFile.name;
            excelName.classList.remove("hidden");
            updateButton();
        }
    });

    runBtn.addEventListener("click", async () => {
        if (photoFiles.length === 0 || !excelFile) {
            showErrorModal("Пожалуйста, загрузите фото и Excel файл");
            return;
        }

        // Слишком много отдельных фото обрывается по таймауту — подсказываем ZIP
        // ещё до отправки, чтобы не ждать впустую. ZIP-архивы не считаем.
        const MAX_DIRECT_PHOTOS = 200;
        const directPhotos = photoFiles.filter((f) => !/\.zip$/i.test(f.name));
        if (directPhotos.length > MAX_DIRECT_PHOTOS) {
            showErrorModal(
                `Слишком много отдельных фотографий: ${directPhotos.length} ` +
                `(за один раз можно не больше ${MAX_DIRECT_PHOTOS}).\n\n` +
                "📦 Запакуйте фотографии в ZIP-архив и прикрепите его — так загрузка " +
                "идёт быстро и без ошибок. Папки внутри архива, в том числе вложенные, " +
                "разбираются автоматически.\n\nМожно приложить и ZIP, и отдельные фото вместе."
            );
            return;
        }

        const companyName = document.getElementById("company-name-photo").value.trim();
        if (!companyName) {
            showErrorModal("Пожалуйста, введите название компании");
            return;
        }

        showFullscreenOverlay("Обработка данных...", "Сопоставление сотрудников, пожалуйста подождите");

        const formData = new FormData();
        formData.append("username", username);
        formData.append("company_name", companyName);
        photoFiles.forEach(photo => formData.append("photos", photo));
        formData.append("excel", excelFile);

        try {
            const response = await AppSec.apiFetch("/api/match", {
                method: "POST",
                body: formData,
            });

            const data = await response.json();

            if (data.success) {
                currentSessionId = data.session_id;
                allResults = data.results || [];
                displaySummary(data.summary, "photo");
                displayResults("current");
                showSuccess("✓ Готово!", "Обработка завершена");
                setTimeout(() => {
                    hideFullscreenOverlay(0);
                    const s = data.summary || {};
                    const totalPhotos = s.total_photos || 0;
                    const matched = s.matched || 0;
                    let msg = `📸 Обработано фотографий: ${totalPhotos}\n✅ Сопоставлено сотрудников: ${matched}\n`;
                    // Мини-инфо по ИИ-проверке спорных совпадений (если включена)
                    const aiChecked = s.ai_checked || 0;
                    if (aiChecked > 0) {
                        msg += `\n🤖 ИИ-проверка спорных (70–85%):\n` +
                               `   • проверено: ${aiChecked}\n` +
                               `   • подтвердил: ${s.ai_confirmed || 0}\n` +
                               `   • отклонил (снял неверные): ${s.ai_rejected || 0}`;
                        if (s.ai_undecided) msg += `\n   • не решил (оставлено как есть): ${s.ai_undecided}`;
                    }
                    showSuccessModal(msg);
                }, 1000);
            } else {
                hideFullscreenOverlay(0);
                showErrorModal(data.error || "Неизвестная ошибка");
            }
        } catch (error) {
            hideFullscreenOverlay(0);
            showErrorModal("Ошибка обработки ответа сервера: " + error.message);
            console.error('Полная ошибка:', error);
        }
    });

    if (googleLinksDrop && googleLinksName) {
        googleLinksDrop.addEventListener("click", () => {
            const input = document.createElement("input");
            input.type = "file";
            input.accept = ".xls,.xlsx";
            input.style.display = "none";
            document.body.appendChild(input);
            input.addEventListener("change", (e) => {
                const f = e.target.files[0];
                if (f) {
                    googleLinksFile = f;
                    googleLinksName.textContent = f.name;
                    googleLinksName.classList.remove("hidden");
                    updateGoogleButton();
                }
                input.remove();
            });
            input.click();
        });

        googleLinksDrop.addEventListener("dragover", e => {
            e.preventDefault();
            googleLinksDrop.classList.add("border-blue-500");
        });
        googleLinksDrop.addEventListener("dragleave", () => googleLinksDrop.classList.remove("border-blue-500"));
        googleLinksDrop.addEventListener("drop", e => {
            e.preventDefault();
            googleLinksDrop.classList.remove("border-blue-500");
            const f = e.dataTransfer.files[0];
            if (f && (f.name.endsWith(".xlsx") || f.name.endsWith(".xls"))) {
                googleLinksFile = f;
                googleLinksName.textContent = f.name;
                googleLinksName.classList.remove("hidden");
                updateGoogleButton();
            }
        });
    }

    if (googleExcelDrop && googleExcelName) {
        googleExcelDrop.addEventListener("click", () => {
            const input = document.createElement("input");
            input.type = "file";
            input.accept = ".xls,.xlsx";
            input.style.display = "none";
            document.body.appendChild(input);
            input.addEventListener("change", (e) => {
                const f = e.target.files[0];
                if (f) {
                    googleExcelFile = f;
                    googleExcelName.textContent = f.name;
                    googleExcelName.classList.remove("hidden");
                    updateGoogleButton();
                }
                input.remove();
            });
            input.click();
        });

        googleExcelDrop.addEventListener("dragover", e => {
            e.preventDefault();
            googleExcelDrop.classList.add("border-green-500");
        });
        googleExcelDrop.addEventListener("dragleave", () => googleExcelDrop.classList.remove("border-green-500"));
        googleExcelDrop.addEventListener("drop", e => {
            e.preventDefault();
            googleExcelDrop.classList.remove("border-green-500");
            const f = e.dataTransfer.files[0];
            if (f && (f.name.endsWith(".xlsx") || f.name.endsWith(".xls"))) {
                googleExcelFile = f;
                googleExcelName.textContent = f.name;
                googleExcelName.classList.remove("hidden");
                updateGoogleButton();
            }
        });
    }

    if (runGoogleBtn) {
        runGoogleBtn.addEventListener("click", async () => {
            if (!googleLinksFile || !googleExcelFile) {
                showErrorModal("Пожалуйста, загрузите оба Excel файла");
                return;
            }

            const companyName = document.getElementById("company-name-google").value.trim();
            if (!companyName) {
                showErrorModal("Пожалуйста, введите название компании");
                return;
            }

            showFullscreenOverlay("Обработка Google Drive...", "Скачивание и сопоставление, пожалуйста подождите");

            const formData = new FormData();
            formData.append("username", username);
            formData.append("company_name", companyName);
            formData.append("links", googleLinksFile);
            formData.append("excel", googleExcelFile);

            try {
                const response = await AppSec.apiFetch("/api/match-google", {
                    method: "POST",
                    body: formData,
                });

                const data = await response.json();

                if (data.success) {
                    currentSessionId = data.session_id;
                    allResults = data.results || [];
                    displaySummary(data.summary, "google");
                    displayResults("google");
                    showSuccess("✓ Готово!", "Фотографии обработаны");
                    setTimeout(() => {
                        hideFullscreenOverlay(0);
                        showSuccessModal(`Скачано: ${data.summary.downloaded_photos}\nСопоставлено: ${data.summary.matched}`);
                    }, 1000);
                } else {
                    hideFullscreenOverlay(0);
                    showErrorModal(data.error || "Неизвестная ошибка");
                }
            } catch (error) {
                hideFullscreenOverlay(0);
                showErrorModal("Ошибка обработки ответа сервера: " + error.message);
                console.error('Полная ошибка:', error);
            }
        });
    }

    const statusFilterPhoto = document.getElementById("status-filter-photo");
    const pageSizeSelectPhoto = document.getElementById("page-size-photo");
    const prevPageBtnPhoto = document.getElementById("prev-page-photo");
    const nextPageBtnPhoto = document.getElementById("next-page-photo");

    if (statusFilterPhoto) {
        statusFilterPhoto.addEventListener("change", () => {
            currentPagePhoto = 1;
            renderResultsPagePhoto();
        });
    }

    const searchPhoto = document.getElementById("search-photo");
    if (searchPhoto) {
        searchPhoto.addEventListener("input", () => {
            currentPagePhoto = 1;
            renderResultsPagePhoto();
        });
    }

    if (pageSizeSelectPhoto) {
        pageSizeSelectPhoto.addEventListener("change", (e) => {
            pageSizePhoto = parseInt(e.target.value);
            currentPagePhoto = 1;
            renderResultsPagePhoto();
        });
    }

    if (prevPageBtnPhoto) {
        prevPageBtnPhoto.addEventListener("click", () => {
            if (currentPagePhoto > 1) {
                currentPagePhoto--;
                renderResultsPagePhoto();
            }
        });
    }

    if (nextPageBtnPhoto) {
        nextPageBtnPhoto.addEventListener("click", () => {
            currentPagePhoto++;
            renderResultsPagePhoto();
        });
    }

    const statusFilterGoogle = document.getElementById("status-filter-google");
    const pageSizeSelectGoogle = document.getElementById("page-size-google");
    const prevPageBtnGoogle = document.getElementById("prev-page-google");
    const nextPageBtnGoogle = document.getElementById("next-page-google");

    if (statusFilterGoogle) {
        statusFilterGoogle.addEventListener("change", () => {
            currentPageGoogle = 1;
            renderResultsPageGoogle();
        });
    }

    const searchGoogle = document.getElementById("search-google");
    if (searchGoogle) {
        searchGoogle.addEventListener("input", () => {
            currentPageGoogle = 1;
            renderResultsPageGoogle();
        });
    }

    if (pageSizeSelectGoogle) {
        pageSizeSelectGoogle.addEventListener("change", (e) => {
            pageSizeGoogle = parseInt(e.target.value);
            currentPageGoogle = 1;
            renderResultsPageGoogle();
        });
    }

    if (prevPageBtnGoogle) {
        prevPageBtnGoogle.addEventListener("click", () => {
            if (currentPageGoogle > 1) {
                currentPageGoogle--;
                renderResultsPageGoogle();
            }
        });
    }

    if (nextPageBtnGoogle) {
        nextPageBtnGoogle.addEventListener("click", () => {
            currentPageGoogle++;
            renderResultsPageGoogle();
        });
    }

    methodSelect.addEventListener("change", (e) => {
        const newMethod = e.target.value;
        switchMethod(newMethod);
    });

    switchMethod(currentMethod);

    console.log("✅ Dashboard загружен для пользователя:", username);
});