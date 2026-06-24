"""
Async uploader for the external verifyx server.

Reads photo bytes directly (no disk dependency) so we can pull from the
`session_files` table and stream onwards without touching local storage.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

import aiohttp
from aiohttp import BasicAuth

logger = logging.getLogger(__name__)


class PhotoUploader:
    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        filial_id: str,
        project_code: str,
        upload_route: Optional[str] = None,
        max_concurrent: int = 30,
    ):
        self.host = host
        self.username = username
        self.password = password
        self.filial_id = filial_id
        self.project_code = project_code
        self.upload_route = upload_route or "/b/vhr/api/v1/core/employee$set_photo"
        self.max_concurrent = max_concurrent

        self.stats: Dict = {
            "total": 0,
            "uploaded": 0,
            "skipped": 0,
            "errors": 0,
            "error_details": [],
        }

    async def upload_single_photo(
        self,
        session: aiohttp.ClientSession,
        employee_id: str,
        photo_bytes: bytes,
        sem: asyncio.Semaphore,
        *,
        content_type: str = "image/jpeg",
        filename: str = "employee_photo.jpg",
    ) -> Tuple[bool, Optional[str]]:
        if not photo_bytes:
            return False, "empty photo"

        data = {
            "employee_id": employee_id,
            "photo_as_face_rec": "Y",
            "photo_sha": "\u00000",
            "is_main": "Y",
        }
        headers = {
            "BiruniUpload": "param",
            "project_code": self.project_code,
            "filial_id": self.filial_id,
        }

        async with sem:
            try:
                form = aiohttp.FormData()
                form.add_field("files[0]", photo_bytes, filename=filename, content_type=content_type)
                form.add_field("param", json.dumps(data), content_type="application/json")
                async with session.post(self.upload_route, headers=headers, data=form) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        return False, f"HTTP {resp.status}: {error_text[:200]}"
                    return True, None
            except Exception as exc:
                return False, f"Exception: {exc}"

    async def upload_batch(
        self,
        employees_data: List[Dict],
        on_progress: Optional[Callable[[int, int], "asyncio.Future"]] = None,
    ) -> Dict:
        """
        Each entry in `employees_data` must look like:
            {
                "employee_id": "12345",
                "photo_bytes": b"...",          # raw image bytes
                "filename": "12345.jpg",        # for logs / form filename
                "content_type": "image/jpeg",   # optional
                "fio": "Иванов Иван"            # optional, used in error logs
            }
        """
        self.stats = {
            "total": len(employees_data),
            "uploaded": 0,
            "skipped": 0,
            "errors": 0,
            "error_details": [],
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
            "auth_error": False,
        }

        sem = asyncio.Semaphore(self.max_concurrent)
        auth = BasicAuth(self.username, self.password)

        async with aiohttp.ClientSession(
            base_url=self.host,
            auth=auth,
            timeout=aiohttp.ClientTimeout(total=300),
        ) as session:
            completed = 0
            for emp in employees_data:
                emp_id = emp.get("employee_id")
                photo_bytes = emp.get("photo_bytes") or b""
                filename = emp.get("filename") or "employee_photo.jpg"
                content_type = emp.get("content_type") or "image/jpeg"

                if not emp_id or not photo_bytes:
                    self.stats["skipped"] += 1
                    completed += 1
                    if on_progress:
                        await on_progress(completed, self.stats["total"])
                    continue

                success, error = await self.upload_single_photo(
                    session, emp_id, photo_bytes, sem,
                    content_type=content_type, filename=filename,
                )
                completed += 1

                if success:
                    self.stats["uploaded"] += 1
                else:
                    self.stats["errors"] += 1
                    self.stats["error_details"].append(
                        {
                            "employee_id": emp_id,
                            "fio": emp.get("fio", "Unknown"),
                            "error": error,
                        }
                    )
                    if "401" in str(error) or "Unauthorized" in str(error):
                        self.stats["auth_error"] = True
                        logger.warning("uploader stopping early: 401 from external server")
                        break

                if on_progress:
                    await on_progress(completed, self.stats["total"])

        self.stats["completed_at"] = datetime.now(timezone.utc).isoformat()
        return self.stats
