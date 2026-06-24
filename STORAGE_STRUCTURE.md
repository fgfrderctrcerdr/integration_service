# 📁 Структура хранения данных VeriPulse

## 🗂️ Файловая структура

```
storage/
├── users.json                    # ✅ Хешированные пароли (для входа)
└── users/
    ├── users.json                # ℹ️ Открытые пароли (для админа)
    ├── mustafa/                  # Папка пользователя "mustafa"
    │   ├── history.json         # История действий
    │   └── sessions/
    │       └── uuid-1234/
    │           ├── input/
    │           │   ├── photos/
    │           │   └── excel/
    │           ├── output/
    │           │   ├── matched/
    │           │   ├── unmatched/
    │           │   └── result.xlsx
    │           ├── logs/
    │           │   └── matching.log
    │           └── meta.json
    └── admin/                    # Папка пользователя "admin"
        ├── history.json
        └── sessions/
            └── ...
```

---

## 📄 Описание файлов

### 1. `storage/users.json` (Хешированные пароли)

**Назначение:** Основной файл для аутентификации. Пароли хешированы SHA-256.

**Формат:**
```json
{
    "mustafa": {
        "password": "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",
        "created_at": "2025-01-08 17:30:45"
    },
    "admin": {
        "password": "8c6976e5b5410415bde908bd4dee15dfb167a9c873fc4bb8a81f6f2ab448a918",
        "created_at": "2025-01-01 12:00:00"
    }
}
```

**Использование:**
- ✅ Проверка пароля при входе
- ✅ Регистрация новых пользователей
- ✅ Безопасное хранение

---

### 2. `storage/users/users.json` (Открытые пароли)

**Назначение:** Дополнительный файл для администратора. Пароли хранятся в открытом виде.

**Формат:**
```json
{
    "mustafa": {
        "password": "password",
        "created_at": "2025-01-08 17:30:45"
    },
    "admin": {
        "password": "admin",
        "created_at": "2025-01-01 12:00:00"
    }
}
```

**Использование:**
- ℹ️ Просмотр паролей администратором
- ℹ️ Восстановление забытых паролей
- ⚠️ Только для внутреннего использования!

---

### 3. `storage/users/{username}/history.json`

**Назначение:** История всех действий пользователя.

**Формат:**
```json
[
    {
        "type": "Upload",
        "status": "Done",
        "files": ["mustafa/sessions/uuid-1234/input/photos/photo1.jpg"],
        "session_id": "uuid-1234",
        "timestamp": "2025-01-08 17:35:00"
    },
    {
        "type": "Matching",
        "status": "Done",
        "matched": "85%",
        "download": "mustafa/sessions/uuid-1234/output/result.xlsx",
        "session_id": "uuid-1234",
        "timestamp": "2025-01-08 17:40:00"
    }
]
```

---

### 4. `storage/users/{username}/sessions/{session_id}/`

**Назначение:** Папка для каждой сессии работы пользователя.

**Структура:**
```
session_id/
├── input/          # Входные данные
│   ├── photos/     # Загруженные фотографии
│   └── excel/      # Загруженные Excel файлы
├── output/         # Результаты
│   ├── matched/    # Совпавшие фото
│   ├── unmatched/  # Несовпавшие фото
│   └── result.xlsx # Итоговый файл
├── logs/           # Логи процесса
│   └── matching.log
└── meta.json       # Метаданные сессии
```

---

## 🔐 Безопасность

### Хеширование паролей

Пароли хешируются с помощью SHA-256:

```python
import hashlib

password = "mypassword"
hashed = hashlib.sha256(password.encode()).hexdigest()
# Результат: 89e01536ac207279409d4de1e5253e01f4a1769e696db0d6062ca9b8f56767c8
```

**Готовые хеши для тестирования:**
| Пароль | SHA-256 Hash |
|--------|--------------|
| `admin` | `8c6976e5b5410415bde908bd4dee15dfb167a9c873fc4bb8a81f6f2ab448a918` |
| `password` | `5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8` |
| `test123` | `ecd71870d1963316a97e3ac3408c9835ad8cf0f3c1bc703527c30265534f75ae` |
| `mustafa` | `89e01536ac207279409d4de1e5253e01f4a1769e696db0d6062ca9b8f56767c8` |

---

## 📊 Workflow

### 1. Регистрация пользователя

```mermaid
graph LR
    A[POST /auth/register] --> B[Валидация]
    B --> C[Хеш пароля]
    C --> D[Сохранить в users.json]
    C --> E[Сохранить в users/users.json]
    D --> F[Создать папку пользователя]
    E --> F
    F --> G[Вернуть success]
```

**Что происходит:**
1. Пользователь отправляет логин и пароль
2. Сервер хеширует пароль
3. Сохраняет в `storage/users.json` (хеш)
4. Сохраняет в `storage/users/users.json` (открытый)
5. Создаёт папку `storage/users/{username}/`

---

### 2. Вход пользователя

```mermaid
graph LR
    A[POST /auth/login] --> B[Загрузить users.json]
    B --> C[Хеш введённого пароля]
    C --> D{Сравнение}
    D -->|Совпадает| E[Вход успешен]
    D -->|Не совпадает| F[Ошибка]
```

**Что происходит:**
1. Пользователь вводит логин и пароль
2. Сервер хеширует введённый пароль
3. Сравнивает с хешем из `storage/users.json`
4. Если совпадает → редирект на `/dashboard`

---

### 3. Загрузка файлов

```mermaid
graph LR
    A[POST /api/upload] --> B[Создать сессию]
    B --> C[UUID]
    C --> D[Создать папки]
    D --> E[Сохранить файлы]
    E --> F[Обновить history.json]
```

---

### 4. Matching

```mermaid
graph LR
    A[POST /api/matching] --> B[Найти сессию]
    B --> C[Запустить matching]
    C --> D[Сохранить result.xlsx]
    D --> E[Записать логи]
    E --> F[Обновить history.json]
```

---

## 🛠️ API Endpoints

### Authentication

| Method | Endpoint | Описание |
|--------|----------|----------|
| `POST` | `/auth/register` | Регистрация нового пользователя |
| `POST` | `/auth/login` | Вход пользователя |

### User Data

| Method | Endpoint | Описание |
|--------|----------|----------|
| `GET` | `/api/history/{username}` | Получить историю пользователя |
| `POST` | `/api/upload` | Загрузить файлы |
| `POST` | `/api/matching` | Запустить matching |

---

## 🧪 Примеры запросов

### Регистрация

```bash
curl -X POST http://127.0.0.1:8000/auth/register \
  -F "username=mustafa" \
  -F "password=mypassword"
```

**Ответ:**
```json
{
    "success": true,
    "message": "Регистрация прошла успешно"
}
```

---

### Вход

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -F "username=mustafa" \
  -F "password=mypassword"
```

**Ответ:**
```json
{
    "success": true,
    "message": "Вход выполнен успешно",
    "redirect": "/dashboard"
}
```

---

### Загрузка файлов

```bash
curl -X POST http://127.0.0.1:8000/api/upload \
  -F "username=mustafa" \
  -F "files=@photo1.jpg" \
  -F "files=@data.xlsx"
```

**Ответ:**
```json
{
    "success": true,
    "session_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "uploaded_files": [
        "mustafa/sessions/f47ac10b.../input/photos/photo1.jpg",
        "mustafa/sessions/f47ac10b.../input/excel/data.xlsx"
    ]
}
```

---

## ⚠️ Важные замечания

### 1. Безопасность `users/users.json`

Файл `storage/users/users.json` содержит **открытые пароли**!

**Рекомендации:**
- ✅ Ограничить доступ к файлу (chmod 600)
- ✅ Не коммитить в Git (.gitignore)
- ✅ Использовать только для внутренних целей
- ⚠️ В продакшене - удалить или зашифровать

**Добавьте в .gitignore:**
```
storage/users/users.json
storage/users.json
storage/users/*/
```

---

### 2. Для продакшена

**Используйте bcrypt вместо SHA-256:**

```python
pip install bcrypt

import bcrypt

# Хеширование
hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

# Проверка
if bcrypt.checkpw(password.encode('utf-8'), stored_hash):
    # Пароль верный
```

---

### 3. Права доступа

```bash
# Ограничить доступ к файлам паролей
chmod 600 storage/users.json
chmod 600 storage/users/users.json

# Только владелец может читать/писать
chmod 700 storage/users/
```

---

## 🎯 Итого

| Файл | Формат паролей | Назначение |
|------|----------------|------------|
| `storage/users.json` | SHA-256 хеш | Вход пользователей |
| `storage/users/users.json` | Открытый текст | Админ панель |
| `storage/users/{user}/history.json` | - | История действий |
| `storage/users/{user}/sessions/` | - | Файлы сессий |

**Автор:** Claude (Anthropic)  
**Дата:** 2025-01-08  
**Версия:** 4.0 (Dual Storage)