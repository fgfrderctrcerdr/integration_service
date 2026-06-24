// profile-menu.js — cookie auth via AppSec.apiFetch.

class ProfileMenu {
    constructor() {
        this.username = AppSec.getCurrentUsername();
        this.profile = null;
        this.selectedPhotoFile = null;
        this.customConfirmResolve = null;

        this.init();
    }

    async init() {
        await this.loadProfile();
        this.setupEventListeners();
        this.setupModalHandlers();
        this.createCustomConfirmModal();
    }

    // ==================== КАСТОМНОЕ МОДАЛЬНОЕ ОКНО ПОДТВЕРЖДЕНИЯ ====================

    createCustomConfirmModal() {
        const modalHTML = `
            <div id="custom-confirm-modal" class="custom-confirm-modal">
                <div class="custom-confirm-content">
                    <div class="custom-confirm-header">
                        <h3>⚠️ Подтверждение</h3>
                    </div>
                    <div class="custom-confirm-body">
                        <p id="custom-confirm-message">Вы уверены?</p>
                    </div>
                    <div class="custom-confirm-footer">
                        <button id="custom-confirm-cancel" class="profile-btn profile-btn-cancel">
                            Отмена
                        </button>
                        <button id="custom-confirm-ok" class="profile-btn profile-btn-danger">
                            Удалить
                        </button>
                    </div>
                </div>
            </div>
        `;

        document.body.insertAdjacentHTML('beforeend', modalHTML);

        // Event listeners
        document.getElementById('custom-confirm-cancel').addEventListener('click', () => {
            this.hideCustomConfirm(false);
        });

        document.getElementById('custom-confirm-ok').addEventListener('click', () => {
            this.hideCustomConfirm(true);
        });
    }

    showCustomConfirm(message) {
        return new Promise((resolve) => {
            this.customConfirmResolve = resolve;
            document.getElementById('custom-confirm-message').textContent = message;
            document.getElementById('custom-confirm-modal').classList.add('show');
        });
    }

    hideCustomConfirm(result) {
        document.getElementById('custom-confirm-modal').classList.remove('show');
        if (this.customConfirmResolve) {
            this.customConfirmResolve(result);
            this.customConfirmResolve = null;
        }
    }

    // ==================== ЗАГРУЗКА ПРОФИЛЯ ====================

    async loadProfile() {
        try {
            const response = await AppSec.apiFetch(`/api/profile/${encodeURIComponent(this.username)}`);
            const data = await response.json();

            if (data.success) {
                this.profile = data.profile;
                this.updateUI();
            }
        } catch (error) {
            console.error("❌ Ошибка загрузки профиля:", error);
        }
    }

    updateUI() {
        // textContent already escapes — no innerHTML used here.
        const avatar = document.getElementById("user-avatar");
        if (avatar) {
            avatar.src = this.profile && this.profile.has_avatar
                ? `${this.profile.avatar_url}?t=${Date.now()}`
                : "/static/images/default-avatar.svg";
        }

        const displayName = document.getElementById("profile-display-name");
        if (displayName && this.profile) {
            displayName.textContent = `${this.profile.first_name} ${this.profile.last_name}`;
        }

        const displayUsername = document.getElementById("profile-display-username");
        if (displayUsername) displayUsername.textContent = `@${this.username}`;

        const nameElement = document.getElementById("profile-user-name");
        if (nameElement && this.profile) {
            nameElement.textContent = `${this.profile.first_name} ${this.profile.last_name}`;
        }

        const usernameElement = document.getElementById("profile-username");
        if (usernameElement) usernameElement.textContent = `@${this.username}`;
    }

    // ==================== EVENT LISTENERS ====================

    setupEventListeners() {
        // ✅ ОБНОВЛЕНО: Клик по триггеру профиля
        const profileTrigger = document.getElementById("profile-trigger");
        const dropdown = document.getElementById("profile-dropdown");

        if (profileTrigger && dropdown) {
            profileTrigger.addEventListener("click", (e) => {
                e.stopPropagation();

                const isOpen = dropdown.classList.contains("show");

                if (isOpen) {
                    dropdown.classList.remove("show");
                    profileTrigger.classList.remove("active");
                } else {
                    dropdown.classList.add("show");
                    profileTrigger.classList.add("active");
                }
            });

            // Закрытие при клике вне меню
            document.addEventListener("click", () => {
                dropdown.classList.remove("show");
                profileTrigger.classList.remove("active");
            });

            dropdown.addEventListener("click", (e) => {
                e.stopPropagation();
            });
        }

        // Пункты меню
        const editProfileBtn = document.getElementById("menu-edit-profile");
        const changePasswordBtn = document.getElementById("menu-change-password");
        const changePhotoBtn = document.getElementById("menu-change-photo");
        const logoutBtn = document.getElementById("menu-logout");

        if (editProfileBtn) {
            editProfileBtn.addEventListener("click", () => this.openEditProfileModal());
        }

        if (changePasswordBtn) {
            changePasswordBtn.addEventListener("click", () => this.openChangePasswordModal());
        }

        if (changePhotoBtn) {
            changePhotoBtn.addEventListener("click", () => this.openChangePhotoModal());
        }

        if (logoutBtn) {
            logoutBtn.addEventListener("click", () => this.logout());
        }
    }

    setupModalHandlers() {
        // ===== МОДАЛКА РЕДАКТИРОВАНИЯ ПРОФИЛЯ =====
        const saveProfileBtn = document.getElementById("save-profile-btn");
        if (saveProfileBtn) {
            saveProfileBtn.addEventListener("click", () => {
                const firstName = document.getElementById("edit-first-name").value.trim();
                const lastName = document.getElementById("edit-last-name").value.trim();

                if (!firstName || !lastName) {
                    this.showModalError("edit-profile-error", "Все поля обязательны");
                    return;
                }

                this.saveProfile(firstName, lastName);
            });
        }

        // Отслеживание изменений для кнопки "Сохранить"
        const editFirstName = document.getElementById("edit-first-name");
        const editLastName = document.getElementById("edit-last-name");

        [editFirstName, editLastName].forEach(input => {
            input?.addEventListener("input", () => {
                const hasChanges =
                    editFirstName.value !== this.profile?.first_name ||
                    editLastName.value !== this.profile?.last_name;

                saveProfileBtn.disabled = !hasChanges;
            });
        });

        // ===== МОДАЛКА СМЕНЫ ЛОГИНА И ПАРОЛЯ =====
        const newUsernameInput = document.getElementById("new-username");
        const newPasswordInput = document.getElementById("new-password");
        const confirmPasswordInput = document.getElementById("confirm-new-password");
        const savePasswordBtn = document.getElementById("save-password-btn");
        const passwordMatchStatus = document.getElementById("password-match-status");

        const checkPasswordMatch = () => {
            const newPassword = newPasswordInput.value;
            const confirmPassword = confirmPasswordInput.value;
            const currentPassword = document.getElementById("current-password").value;
            const newUsername = newUsernameInput.value.trim();

            // Проверка: хотя бы одно поле должно быть заполнено
            const hasNewUsername = newUsername.length > 0;
            const hasNewPassword = newPassword.length > 0;

            // Если нет изменений - кнопка неактивна
            if (!hasNewUsername && !hasNewPassword) {
                savePasswordBtn.disabled = true;
                passwordMatchStatus.textContent = "";
                passwordMatchStatus.style.display = "none";
                return;
            }

            // Текущий пароль обязателен всегда
            if (!currentPassword) {
                savePasswordBtn.disabled = true;
                return;
            }

            // Если меняется только логин (без пароля)
            if (hasNewUsername && !hasNewPassword) {
                savePasswordBtn.disabled = false;
                passwordMatchStatus.textContent = "";
                passwordMatchStatus.style.display = "none";
                return;
            }

            // Если меняется пароль - нужна валидация
            if (hasNewPassword) {
                // Проверка длины
                if (newPassword.length < 8) {
                    passwordMatchStatus.textContent = "⚠ Пароль должен быть не менее 8 символов";
                    passwordMatchStatus.className = "profile-error-message";
                    passwordMatchStatus.style.display = "block";
                    savePasswordBtn.disabled = true;
                    return;
                }

                // Проверка совпадения
                if (!confirmPassword) {
                    passwordMatchStatus.textContent = "";
                    passwordMatchStatus.style.display = "none";
                    savePasswordBtn.disabled = true;
                    return;
                }

                if (newPassword === confirmPassword) {
                    passwordMatchStatus.textContent = "✓ Пароли совпадают";
                    passwordMatchStatus.className = "profile-success-message";
                    passwordMatchStatus.style.display = "block";
                    confirmPasswordInput.classList.remove("error");
                    savePasswordBtn.disabled = false;
                } else {
                    passwordMatchStatus.textContent = "✗ Пароли не совпадают";
                    passwordMatchStatus.className = "profile-error-message";
                    passwordMatchStatus.style.display = "block";
                    confirmPasswordInput.classList.add("error");
                    savePasswordBtn.disabled = true;
                }
            }
        };

        // Добавляем слушатели на все поля
        newPasswordInput?.addEventListener("input", checkPasswordMatch);
        confirmPasswordInput?.addEventListener("input", checkPasswordMatch);
        document.getElementById("current-password")?.addEventListener("input", checkPasswordMatch);
        newUsernameInput?.addEventListener("input", checkPasswordMatch);

        savePasswordBtn?.addEventListener("click", () => {
            const currentPassword = document.getElementById("current-password").value;
            const newUsername = newUsernameInput.value.trim();
            const newPassword = newPasswordInput.value;
            const confirmPassword = confirmPasswordInput.value;

            // Валидация
            if (!currentPassword) {
                this.showModalError("change-password-error", "Введите текущий пароль");
                return;
            }

            if (!newUsername && !newPassword) {
                this.showModalError("change-password-error", "Укажите новый логин или новый пароль");
                return;
            }

            if (newPassword && newPassword !== confirmPassword) {
                this.showModalError("change-password-error", "Пароли не совпадают");
                return;
            }

            if (newPassword && newPassword.length < 8) {
                this.showModalError("change-password-error", "Новый пароль должен быть не менее 8 символов");
                return;
            }

            this.changeLoginPassword(currentPassword, newUsername, newPassword);
        });

        // ===== МОДАЛКА СМЕНЫ ФОТО =====
        const photoUploadArea = document.getElementById("photo-upload-area");
        const photoFileInput = document.getElementById("photo-file-input");
        const savePhotoBtn = document.getElementById("save-photo-btn");
        const deletePhotoBtn = document.getElementById("delete-photo-btn");

        // Клик по зоне загрузки
        photoUploadArea?.addEventListener("click", () => {
            photoFileInput.click();
        });

        // Выбор файла
        photoFileInput?.addEventListener("change", (e) => {
            const file = e.target.files[0];
            if (file) {
                this.handlePhotoSelection(file);
            }
        });

        // Drag & Drop
        photoUploadArea?.addEventListener("dragover", (e) => {
            e.preventDefault();
            photoUploadArea.classList.add("dragging");
        });

        photoUploadArea?.addEventListener("dragleave", () => {
            photoUploadArea.classList.remove("dragging");
        });

        photoUploadArea?.addEventListener("drop", (e) => {
            e.preventDefault();
            photoUploadArea.classList.remove("dragging");

            const file = e.dataTransfer.files[0];
            if (file) {
                this.handlePhotoSelection(file);
            }
        });

        // Кнопка сохранения фото
        savePhotoBtn?.addEventListener("click", () => {
            if (this.selectedPhotoFile) {
                this.uploadPhoto(this.selectedPhotoFile);
            }
        });

        // Кнопка удаления фото
        deletePhotoBtn?.addEventListener("click", async () => {
            // ✅ КАСТОМНОЕ ПОДТВЕРЖДЕНИЕ
            const confirmed = await this.showCustomConfirm("Вы уверены, что хотите удалить фото профиля?");
            if (confirmed) {
                await this.deletePhoto();
            }
        });
    }

    // ==================== ОТКРЫТИЕ МОДАЛОК ====================

    openEditProfileModal() {
        const modal = document.getElementById("edit-profile-modal");
        if (modal) {
            document.getElementById("edit-first-name").value = this.profile.first_name;
            document.getElementById("edit-last-name").value = this.profile.last_name;
            document.getElementById("save-profile-btn").disabled = true;

            this.hideModalMessages("edit-profile");
            modal.classList.add("show");
        }
        this.closeDropdown();
    }

    openChangePasswordModal() {
        const modal = document.getElementById("change-password-modal");
        if (modal) {
            console.log("✅ Открытие модалки изменения логина/пароля");

            // Показываем текущий логин
            const currentUsernameDisplay = document.getElementById("current-username-display");
            if (currentUsernameDisplay) {
                currentUsernameDisplay.value = this.username;
            }

            // Очищаем все поля
            document.getElementById("new-username").value = "";
            document.getElementById("current-password").value = "";
            document.getElementById("new-password").value = "";
            document.getElementById("confirm-new-password").value = "";
            document.getElementById("password-match-status").textContent = "";
            document.getElementById("save-password-btn").disabled = true;

            this.hideModalMessages("change-password");
            modal.classList.add("show");
        } else {
            console.error("❌ Модальное окно change-password-modal не найдено!");
        }
        this.closeDropdown();
    }

    openChangePhotoModal() {
        const modal = document.getElementById("change-photo-modal");
        if (modal) {
            const currentPreview = document.getElementById("current-photo-preview");
            const deleteBtn = document.getElementById("delete-photo-btn");

            if (this.profile.has_avatar) {
                currentPreview.src = this.profile.avatar_url + "?t=" + Date.now();
                deleteBtn.style.display = "block";
            } else {
                currentPreview.src = "/static/images/default-avatar.svg";
                deleteBtn.style.display = "none";
            }

            // Сброс выбора файла
            this.selectedPhotoFile = null;
            document.getElementById("new-photo-preview-container").style.display = "none";
            document.getElementById("save-photo-btn").style.display = "none";
            document.getElementById("photo-file-input").value = "";

            this.hideModalMessages("change-photo");
            modal.classList.add("show");
        }
        this.closeDropdown();
    }

    closeDropdown() {
        const dropdown = document.getElementById("profile-dropdown");
        const trigger = document.getElementById("profile-trigger");

        if (dropdown) {
            dropdown.classList.remove("show");
        }

        if (trigger) {
            trigger.classList.remove("active");
        }
    }

    // ==================== ОБРАБОТКА ФОТО ====================

    handlePhotoSelection(file) {
        // Проверка типа
        const allowedTypes = ["image/jpeg", "image/jpg", "image/png"];
        if (!allowedTypes.includes(file.type)) {
            this.showModalError("change-photo-error", "Допустимые форматы: JPG, PNG");
            return;
        }

        // Проверка размера (5MB)
        if (file.size > 5 * 1024 * 1024) {
            this.showModalError("change-photo-error", "Размер файла не должен превышать 5MB");
            return;
        }

        this.selectedPhotoFile = file;

        // Показываем превью
        const reader = new FileReader();
        reader.onload = (e) => {
            const preview = document.getElementById("new-photo-preview");
            preview.src = e.target.result;
            document.getElementById("new-photo-preview-container").style.display = "block";
            document.getElementById("save-photo-btn").style.display = "block";
        };
        reader.readAsDataURL(file);

        this.hideModalMessages("change-photo");
    }

    // ==================== API ЗАПРОСЫ ====================

    async saveProfile(firstName, lastName) {
        try {
            const response = await AppSec.apiFetch(`/api/profile/${encodeURIComponent(this.username)}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ first_name: firstName, last_name: lastName }),
            });
            const data = await response.json();

            if (data.success) {
                await this.loadProfile();
                this.showModalSuccess("edit-profile-success", "Профиль успешно обновлён");

                setTimeout(() => {
                    this.closeModal("edit-profile-modal");
                }, 1500);
            } else {
                this.showModalError("edit-profile-error", data.error || "Ошибка сохранения");
            }
        } catch (error) {
            this.showModalError("edit-profile-error", "Ошибка соединения с сервером");
        }
    }

    async changeLoginPassword(currentPassword, newUsername, newPassword) {
        try {
            const body = {
                current_password: currentPassword
            };

            if (newUsername) body.new_username = newUsername;
            if (newPassword) body.new_password = newPassword;

            const response = await AppSec.apiFetch(`/api/profile/${encodeURIComponent(this.username)}/credentials`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });

            const data = await response.json();

            if (data.success) {
                // ✅ ЕСЛИ ИЗМЕНИЛСЯ ЛОГИН - РАЗЛОГИНИВАЕМ И ОТПРАВЛЯЕМ НА СТРАНИЦУ ВХОДА
                if (data.should_logout) {
                    this.showModalSuccess("change-password-success",
                        `Логин успешно изменен на "${data.new_username}"!\n\nСейчас вы будете перенаправлены на страницу входа.`);

                    setTimeout(async () => {
                        // Вызываем logout на сервере
                        try {
                            await fetch('/api/logout', {
                                method: 'POST',
                                credentials: 'include'
                            });
                        } catch (error) {
                            console.error('Ошибка logout:', error);
                        }

                        // Очищаем все данные пользователя
                        localStorage.clear();

                        // Перенаправляем на страницу входа
                        window.location.href = "/";
                    }, 2500);
                } else {
                    // Если изменился только пароль
                    this.showModalSuccess("change-password-success", "Пароль успешно изменён");

                    setTimeout(() => {
                        this.closeModal("change-password-modal");
                    }, 1500);
                }
            } else {
                this.showModalError("change-password-error", data.error || "Ошибка изменения данных");
            }
        } catch (error) {
            console.error("Ошибка:", error);
            this.showModalError("change-password-error", "Ошибка соединения с сервером");
        }
    }

    async uploadPhoto(file) {
        const formData = new FormData();
        formData.append("photo", file);
        try {
            const response = await AppSec.apiFetch(`/api/profile/${encodeURIComponent(this.username)}/photo`, {
                method: "POST",
                body: formData,
            });
            const data = await response.json();

            if (data.success) {
                await this.loadProfile();
                this.showModalSuccess("change-photo-success", "Фото успешно загружено");

                setTimeout(() => {
                    this.closeModal("change-photo-modal");
                }, 1500);
            } else {
                this.showModalError("change-photo-error", data.error || "Ошибка загрузки фото");
            }
        } catch (error) {
            this.showModalError("change-photo-error", "Ошибка соединения с сервером");
        }
    }

    async deletePhoto() {
        try {
            const response = await AppSec.apiFetch(`/api/profile/${encodeURIComponent(this.username)}/photo`, {
                method: "DELETE",
            });
            const data = await response.json();

            if (data.success) {
                await this.loadProfile();
                this.showModalSuccess("change-photo-success", "Фото успешно удалено");

                // Обновляем UI
                document.getElementById("current-photo-preview").src = "/static/images/default-avatar.svg";
                document.getElementById("delete-photo-btn").style.display = "none";
            } else {
                this.showModalError("change-photo-error", data.error || "Ошибка удаления фото");
            }
        } catch (error) {
            this.showModalError("change-photo-error", "Ошибка соединения с сервером");
        }
    }

    // ==================== ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ ====================

    closeModal(modalId) {
        const modal = document.getElementById(modalId);
        if (modal) {
            modal.classList.remove("show");
        }
    }

    showModalError(elementId, message) {
        const element = document.getElementById(elementId);
        if (element) {
            element.textContent = message;
            element.style.display = "block";
        }
    }

    showModalSuccess(elementId, message) {
        const element = document.getElementById(elementId);
        if (element) {
            element.textContent = message;
            element.style.display = "block";
        }
    }

    hideModalMessages(prefix) {
        const errorElement = document.getElementById(`${prefix}-error`);
        const successElement = document.getElementById(`${prefix}-success`);

        if (errorElement) {
            errorElement.style.display = "none";
            errorElement.textContent = "";
        }

        if (successElement) {
            successElement.style.display = "none";
            successElement.textContent = "";
        }
    }

    async logout() {
        try {
            await fetch("/api/logout", { method: "POST", credentials: "include" });
        } catch (_e) {}
        AppSec.clearCurrentUsername();
        window.location.href = "/";
    }
}

// Инициализация после загрузки DOM
document.addEventListener("DOMContentLoaded", () => {
    window.profileMenu = new ProfileMenu();
    console.log("✅ ProfileMenu инициализирован");
});