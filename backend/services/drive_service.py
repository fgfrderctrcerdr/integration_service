# backend/services/drive_service.py
"""
Google Drive сервис с:
- RETRY механизмом (3 попытки)
- Поддержкой папок (скачивает все файлы из папки)
- Проверкой изображений PIL
- Разными форматами ссылок
- Детальным логированием
"""
from pathlib import Path
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io
from PIL import Image
import time
from typing import List, Dict, Optional, Tuple, Callable

# Apply pixel-bomb cap globally for any Image.open in this module.
from backend.utils.security import MAX_IMAGE_PIXELS, ALLOWED_IMAGE_FORMATS

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class GoogleDriveService:
    """Сервис для работы с Google Drive"""

    SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
    RETRY_COUNT = 3  # Количество попыток
    RETRY_DELAY = 1  # Секунды между попытками

    def __init__(self, service_account_file: str = "backend/drive.json"):
        """Инициализация сервиса"""
        service_account_path = Path(service_account_file)

        if not service_account_path.exists():
            raise FileNotFoundError(f"Service account файл не найден: {service_account_file}")

        # Авторизация
        credentials = service_account.Credentials.from_service_account_file(
            str(service_account_path),
            scopes=self.SCOPES
        )

        self.service = build('drive', 'v3', credentials=credentials)
        print(f"[GoogleDriveService] ✅ Авторизация успешна")

    @staticmethod
    def extract_drive_id(link: str) -> Tuple[Optional[str], str]:
        """
        Извлечение ID из ссылки Google Drive

        Поддерживаемые форматы:
        - https://drive.google.com/file/d/FILE_ID/view
        - https://drive.google.com/open?id=FILE_ID
        - https://drive.google.com/drive/folders/FOLDER_ID

        Returns:
            (file_id, link_type) где link_type = "file" | "folder" | "invalid"
        """
        try:
            link = link.strip()

            # Формат: /file/d/ID/
            if "drive.google.com/file/d/" in link:
                file_id = link.split("/d/")[1].split("/")[0]
                return file_id, "file"

            # Формат: open?id=ID
            elif "drive.google.com/open?id=" in link:
                file_id = link.split("open?id=")[1].split("&")[0]
                return file_id, "file"

            # Формат: /folders/ID
            elif "drive.google.com/drive/folders/" in link:
                folder_id = link.split("/folders/")[1].split("?")[0]
                return folder_id, "folder"

            else:
                return None, "invalid"

        except Exception as e:
            print(f"[GoogleDriveService] ⚠️  Ошибка парсинга ссылки: {e}")
            return None, "invalid"

    def download_file_with_retry(
            self,
            file_id: str,
            save_path: Path,
            retries: int = None
    ) -> Tuple[bool, str]:
        """
        Скачивание файла с RETRY механизмом

        Args:
            file_id: ID файла в Google Drive
            save_path: Путь для сохранения
            retries: Количество попыток (по умолчанию RETRY_COUNT)

        Returns:
            (success, status) где status = "DOWNLOADED" | "CORRUPT_IMAGE" | "API_ERROR: ..."
        """
        if retries is None:
            retries = self.RETRY_COUNT

        for attempt in range(1, retries + 1):
            try:
                # Скачивание
                request = self.service.files().get_media(fileId=file_id)
                fh = io.FileIO(str(save_path), "wb")
                downloader = MediaIoBaseDownload(fh, request)

                done = False
                while not done:
                    status, done = downloader.next_chunk()

                fh.close()

                # Validate magic bytes, format and dimensions.
                try:
                    with Image.open(save_path) as img:
                        img.verify()
                    with Image.open(save_path) as img:
                        fmt = (img.format or "").upper()
                        width, height = img.size
                    if fmt not in ALLOWED_IMAGE_FORMATS:
                        save_path.unlink(missing_ok=True)
                        return False, "FORMAT_NOT_ALLOWED"
                    if width * height > MAX_IMAGE_PIXELS:
                        save_path.unlink(missing_ok=True)
                        return False, "IMAGE_TOO_LARGE"
                    return True, "DOWNLOADED"

                except Exception:
                    save_path.unlink(missing_ok=True)
                    return False, "CORRUPT_IMAGE"

            except Exception as e:
                error_msg = str(e)

                # Если это последняя попытка - возвращаем ошибку
                if attempt >= retries:
                    return False, f"API_ERROR: {error_msg}"

                # Иначе - ждем и пробуем снова
                print(f"[GoogleDriveService] ⚠️  Попытка {attempt}/{retries} не удалась, ждем {self.RETRY_DELAY}с...")
                time.sleep(self.RETRY_DELAY)

        return False, "UNKNOWN_ERROR"

    def download_from_folder(
            self,
            folder_id: str,
            fio: str,
            employee_id: str,
            download_dir: Path
    ) -> List[Dict]:
        """
        Скачивание ВСЕХ файлов из папки

        Args:
            folder_id: ID папки в Google Drive
            fio: ФИО сотрудника
            employee_id: ID сотрудника
            download_dir: Папка для сохранения

        Returns:
            Список результатов для каждого файла
        """
        results = []

        try:
            # Получаем список файлов в папке
            response = self.service.files().list(
                q=f"'{folder_id}' in parents and trashed=false",
                fields="files(id, name, mimeType)"
            ).execute()

            items = response.get('files', [])

            if not items:
                results.append({
                    "fio": fio,
                    "employee_id": employee_id,
                    "filename": "",
                    "status": "NO_IMAGE_IN_FOLDER"
                })
                return results

            # Скачиваем каждый файл
            for idx, item in enumerate(items, 1):
                file_id = item['id']
                mime_type = item.get('mimeType', "")

                # Определяем расширение
                ext = "jpg"
                if "png" in mime_type.lower():
                    ext = "png"
                elif "gif" in mime_type.lower():
                    ext = "gif"
                elif "jpeg" in mime_type.lower():
                    ext = "jpg"

                # ФОРМАТ: ID.jpg (или ID_1.jpg, ID_2.jpg для нескольких файлов)
                if idx == 1:
                    filename = f"{employee_id}.{ext}"
                else:
                    filename = f"{employee_id}_{idx}.{ext}"

                save_path = download_dir / filename

                # Скачиваем
                success, status = self.download_file_with_retry(file_id, save_path)

                results.append({
                    "fio": fio,
                    "employee_id": employee_id,
                    "filename": filename if success else "",
                    "status": status,
                    "file_in_folder": f"{idx}/{len(items)}"
                })

                print(f"[GoogleDriveService] [{status}] {employee_id} (файл {idx}/{len(items)})")

        except Exception as e:
            results.append({
                "fio": fio,
                "employee_id": employee_id,
                "filename": "",
                "status": f"NO_ACCESS: {str(e)}"
            })

        return results

    def download_single_file(
            self,
            file_id: str,
            fio: str,
            employee_id: str,
            download_dir: Path,
            ext: str = "jpg"
    ) -> Dict:
        """
        Скачивание одного файла

        Args:
            file_id: ID файла
            fio: ФИО сотрудника
            employee_id: ID сотрудника
            download_dir: Папка для сохранения
            ext: Расширение файла

        Returns:
            Результат скачивания
        """
        # ФОРМАТ: ID.jpg
        filename = f"{employee_id}.{ext}"
        save_path = download_dir / filename

        # Скачиваем с retry
        success, status = self.download_file_with_retry(file_id, save_path)

        return {
            "fio": fio,
            "employee_id": employee_id,
            "filename": filename if success else "",
            "status": status
        }

    def download_batch(
            self,
            items: List[Dict],
            download_dir: Path,
            session_id: str = None,
            progress_callback: Callable[[int, int, str], None] = None
    ) -> List[Dict]:
        """
        Пакетное скачивание файлов

        Args:
            items: Список элементов с полями:
                - fio: ФИО сотрудника
                - employee_id: ID сотрудника
                - photo_link: Ссылка на Google Drive
            download_dir: Папка для сохранения
            session_id: ID сессии (опционально)
            progress_callback: Callback для прогресса (current, total, filename)

        Returns:
            Список результатов для каждого элемента
        """
        all_results = []
        total = len(items)

        print(f"[GoogleDriveService] 📥 Начало скачивания {total} элементов...")

        for idx, item in enumerate(items, 1):
            fio = item.get("fio", "Unknown")
            employee_id = item.get("employee_id", "UNKNOWN")
            link = item.get("photo_link", "")

            # Вызываем callback для прогресса
            if progress_callback:
                progress_callback(idx, total, fio)

            # Извлекаем ID из ссылки
            drive_id, link_type = self.extract_drive_id(link)

            if link_type == "invalid" or drive_id is None:
                all_results.append({
                    "fio": fio,
                    "employee_id": employee_id,
                    "filename": "",
                    "status": "INVALID_LINK"
                })
                print(f"[GoogleDriveService] [INVALID_LINK] {fio}")
                continue

            try:
                if link_type == "file":
                    # Одиночный файл
                    result = self.download_single_file(
                        drive_id,
                        fio,
                        employee_id,
                        download_dir
                    )
                    all_results.append(result)
                    print(f"[GoogleDriveService] [{result['status']}] {fio}")

                elif link_type == "folder":
                    # Папка - скачиваем все файлы
                    folder_results = self.download_from_folder(
                        drive_id,
                        fio,
                        employee_id,
                        download_dir
                    )
                    all_results.extend(folder_results)

            except Exception as e:
                all_results.append({
                    "fio": fio,
                    "employee_id": employee_id,
                    "filename": "",
                    "status": f"ERROR: {str(e)}"
                })
                print(f"[GoogleDriveService] [ERROR] {fio}: {e}")

        # Итоговая статистика
        downloaded = sum(1 for r in all_results if r["status"] == "DOWNLOADED")
        print(f"[GoogleDriveService] ✅ Скачано: {downloaded}/{len(all_results)}")

        return all_results