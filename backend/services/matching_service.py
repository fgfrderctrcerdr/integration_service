# backend/services/matching_service.py
"""
✅ СТРОГАЯ ВЕРСИЯ (рекомендуется если важна точность)

Изменения относительно базовой версии:
1. Используется calculate_match_percent вместо calculate_similarity
2. calculate_match_percent более строгий:
   - Проверяет фамилию и имя отдельно
   - Требует совпадение первой буквы фамилии
   - Требует фамилию ≥ 70%, имя ≥ 60%

Это исключает false positives типа:
❌ "Исроил Баходиров" → "Баходиров_Дилмурод"
"""
from typing import Dict, List, Tuple
import os
import pandas as pd
from pathlib import Path
import shutil
from functools import lru_cache

try:
    from rapidfuzz import fuzz

    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False


def _log(message: str):
    print(message, flush=True)


# Разделители в именах файлов фото («Ivanov_Ivan_shifokor») → пробел, чтобы ФИО
# разбивалось на части корректно.
import re as _re
_SEP = _re.compile(r"[_\-.,/]+")

# Слова-должности/отделы в именах файлов — мусор для сопоставления ФИО, убираем.
_JOB_STOPWORDS = {
    "shifokor", "shifocar", "shifkor", "vrach", "laborant", "hamshira", "hamshirasi",
    "navbatchi", "reanimatolog", "reanimatologiya", "kardioxirurg", "kardiolog",
    "kardiologiya", "xirurg", "transplantolog", "urolog", "urologiya", "ginekolog",
    "ginekologiya", "terapevt", "pediatr", "statist", "rentgen", "rentgenolog",
    "biotibbiyot", "gematologiya", "onkologiya", "nevrolog", "anesteziolog", "mudiri",
    "mudir", "boshlig", "boshligi", "bolim", "limi", "kichik", "tibbiy", "xodim",
    "bolalar", "katta", "oddiy", "professor", "dotsent", "akusher", "stomatolog",
    "ordinator", "intern", "massajist", "dietolog", "epidemiolog", "sanitar",
}


class MatchingService:
    MATCH_THRESHOLD = 70.0
    SMART_MATCH_THRESHOLD = 85.0

    # Пороги нового (строгого) сопоставления ФИО — против ложных совпадений.
    SURNAME_MIN = 80.0   # фамилия должна совпадать сильно (full ratio)
    FIRST_MIN = 72.0     # имя тоже обязано совпасть
    FINAL_MIN = 70.0     # минимум, который вообще возвращаем; приём решает accept_floor

    @staticmethod
    def smart_split_words(text: str) -> str:
        if not text or ' ' in text:
            return text
        import re
        return re.sub(r'(?<!^)(?<![\s\'])(?=[A-ZА-Я])', ' ', text)

    @staticmethod
    @lru_cache(maxsize=1000)
    def normalize_fio(fio: str) -> str:
        if not fio:
            return ""
        fio = _SEP.sub(" ", fio)
        fio = MatchingService.smart_split_words(fio)
        fio = fio.lower().replace("ё", "е")
        for apos in ["'", "'", "'", "`", "ʻ", "ʼ", "′"]:
            fio = fio.replace(apos, "'")
        uzbek_chars = {"oʻ": "o'", "gʻ": "g'", "ў": "o'", "ғ": "g'"}
        for old, new in uzbek_chars.items():
            fio = fio.replace(old, new)
        return " ".join(fio.strip().split())

    @staticmethod
    def split_fio(fio: str) -> Dict[str, str]:
        parts = MatchingService.normalize_fio(fio).split()
        return {
            "last": parts[0] if len(parts) > 0 else "",
            "first": parts[1] if len(parts) > 1 else "",
            "middle": parts[2] if len(parts) > 2 else ""
        }

    @staticmethod
    @lru_cache(maxsize=5000)
    def calculate_similarity(str1: str, str2: str) -> float:
        if not str1 or not str2:
            return 0.0
        str1 = str1.lower().strip()
        str2 = str2.lower().strip()
        if str1 == str2:
            return 100.0
        if RAPIDFUZZ_AVAILABLE:
            return fuzz.partial_ratio(str1, str2)
        else:
            if str1 in str2 or str2 in str1:
                return 80.0
            return 0.0

    @staticmethod
    @lru_cache(maxsize=10000)
    def calculate_match_percent(excel_fio: str, system_fio: str) -> float:
        """
        ✅ СТРОГИЙ МЕТОД - проверяет фамилию и имя отдельно
        """
        e = MatchingService.split_fio(excel_fio)
        s = MatchingService.split_fio(system_fio)

        # Проверка первой буквы фамилии
        if e["last"] and s["last"]:
            if e["last"][0] != s["last"][0]:
                return 0.0

        scores = []
        weights = []

        # Фамилия (обязательна, строго)
        if e["last"] and s["last"]:
            last_score = MatchingService.calculate_similarity(e["last"], s["last"])
            if last_score < 70.0:
                return 0.0
            scores.append(last_score)
            weights.append(0.5)
        else:
            return 0.0

        # Имя (обязательно)
        if e["first"] and s["first"]:
            first_score = MatchingService.calculate_similarity(e["first"], s["first"])
            if first_score < 60.0:
                return 0.0
            scores.append(first_score)
            weights.append(0.3)
        else:
            scores.append(50.0)
            weights.append(0.3)

        # Отчество (опционально)
        if e["middle"] and s["middle"]:
            middle_score = MatchingService.calculate_similarity(e["middle"], s["middle"])
            scores.append(middle_score)
            weights.append(0.2)
        else:
            scores.append(70.0)
            weights.append(0.2)

        total_weight = sum(weights)
        normalized_weights = [w / total_weight for w in weights]
        weighted_score = sum(score * weight for score, weight in zip(scores, normalized_weights))

        return round(weighted_score, 2)

    @staticmethod
    def is_likely_surname(word: str) -> bool:
        if not word or len(word) < 3:
            return False

        word = word.lower()
        surname_endings = [
            'ов', 'ова', 'ев', 'ева', 'ин', 'ина',
            'ский', 'ская', 'цкий', 'цкая',
            'ич', 'ович', 'евич', 'овна', 'евна',
            'ук', 'юк', 'енко', 'ко'
        ]

        return any(word.endswith(ending) for ending in surname_endings)

    @staticmethod
    def extract_name_parts(fio: str) -> List[str]:
        normalized = MatchingService.normalize_fio(fio)
        parts = [p for p in normalized.split() if len(p) > 2]
        return parts

    @staticmethod
    @lru_cache(maxsize=10000)
    def smart_match_any_order(fio1: str, fio2: str) -> float:
        """
        ✅ СТРОГОЕ сопоставление - требует совпадения И фамилии И имени
        """
        parts1 = MatchingService.extract_name_parts(fio1)
        parts2 = MatchingService.extract_name_parts(fio2)

        if not parts1 or not parts2:
            return 0.0

        if len(parts1) < 2 or len(parts2) < 2:
            return 0.0

        matches = []
        used_parts2 = set()

        for p1 in parts1:
            best_match = None
            best_score = 0
            best_p2 = None

            for p2 in parts2:
                if p2 in used_parts2:
                    continue

                score = MatchingService.calculate_similarity(p1, p2)

                if score > best_score:
                    best_score = score
                    best_match = p2
                    best_p2 = p2

            if best_match and best_score >= 70.0:
                is_surname = MatchingService.is_likely_surname(p1) or MatchingService.is_likely_surname(best_match)
                matches.append((p1, best_match, best_score, is_surname))
                used_parts2.add(best_p2)

        # Минимум 2 совпадения
        if len(matches) < 2:
            return 0.0

        # Должна быть фамилия
        has_surname = any(is_surname for _, _, _, is_surname in matches)
        if not has_surname:
            if len(matches) != min(len(parts1), len(parts2)):
                return 0.0

        # Все слова должны совпасть
        min_parts = min(len(parts1), len(parts2))
        if len(matches) < min_parts:
            return 0.0

        avg_score = sum(score for _, _, score, _ in matches) / len(matches)

        if has_surname:
            avg_score = min(100.0, avg_score * 1.05)

        return round(avg_score, 2)

    @staticmethod
    def name_tokens(fio: str) -> List[str]:
        """Токены ФИО без должностей и однобуквенного мусора (короткие куски
        вроде 'ra','no','ja' оставляем — нужны для склейки разбитых имён)."""
        return [
            t for t in MatchingService.normalize_fio(fio).split()
            if len(t) >= 2 and t not in _JOB_STOPWORDS
        ]

    @staticmethod
    @lru_cache(maxsize=50000)
    def _tok_ratio(a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        if a == b:
            return 100.0
        if RAPIDFUZZ_AVAILABLE:
            return fuzz.ratio(a, b)
        return 80.0 if (a in b or b in a) else 0.0

    @staticmethod
    def _best_part(target: str, toks: tuple) -> float:
        """Лучшее сходство target с любым токеном ИЛИ склейкой двух соседних
        (фамилия/имя в имени файла бывает разбита: 'Artikq'+'djayev')."""
        best = 0.0
        for i, t in enumerate(toks):
            best = max(best, MatchingService._tok_ratio(target, t))
            if i + 1 < len(toks):
                best = max(best, MatchingService._tok_ratio(target, t + toks[i + 1]))
        return best

    @staticmethod
    @lru_cache(maxsize=20000)
    def match_score(excel_fio: str, photo_fio: str) -> float:
        """
        Строгое сопоставление: excel_fio — чистое ФИО из таблицы (фамилия=токен0,
        имя=токен1); photo_fio — имя файла фото. Требуем сильное совпадение И
        фамилии (≥SURNAME_MIN, full ratio — не partial, чтобы 'azizova'≠'alimova'),
        И имени (≥FIRST_MIN). Иначе 0 — лучше без фото, чем чужое фото.
        """
        e = MatchingService.name_tokens(excel_fio)
        p = MatchingService.name_tokens(photo_fio)
        if len(e) < 2 or len(p) < 2:
            return 0.0
        head = tuple(p[:8])  # ФИО в начале имени файла; хвост (должности) игнорируем
        ls = MatchingService._best_part(e[0], head)
        fs = MatchingService._best_part(e[1], head)
        if ls < MatchingService.SURNAME_MIN or fs < MatchingService.FIRST_MIN:
            return 0.0
        ps = MatchingService._best_part(e[2], head) if len(e) > 2 else 80.0
        score = 0.5 * ls + 0.35 * fs + 0.15 * max(ps, 60.0)
        score = round(min(100.0, score), 2)
        return score if score >= MatchingService.FINAL_MIN else 0.0

    @staticmethod
    def match_employees_photo_method(
            photos_dir: str,
            employees_excel_path: str,
            session_dir: Path
    ) -> Dict:
        """
        Score every (photo, employee) pair, then assign greedily starting from
        the best score. This avoids the "first photo wins" bias of the old
        per-photo loop, where a 70% match could lock out a 100% match for the
        same employee just because it appeared earlier in the file list.
        """
        _log("[MatchingService] Photo matching (global best-first)")

        photos_dir = Path(photos_dir)

        employees = pd.read_excel(employees_excel_path, dtype=str)
        employees.columns = employees.columns.str.strip()

        # Распознаём колонки по НОРМАЛИЗОВАННОМУ имени (убираем точки/пробелы/знаки),
        # чтобы ловить «Ф.И.О.», «ФИО сотрудника», «Табельный №», «Employee ID» и т.п.
        def _norm_col(c):
            return _re.sub(r"[^0-9A-ZА-Я]", "", str(c or "").upper())

        cols = [(c, _norm_col(c)) for c in employees.columns]

        def _find(keys):
            for key in keys:
                for orig, norm in cols:
                    if key in norm:
                        return orig
            return None

        fio_column = _find(["ФИО", "FIO", "ФИШ", "FISH", "ФАМИЛ", "ПОЛНОЕИМЯ", "СОТРУДНИК", "NAME", "ИМЯ"])
        id_column = _find(["EMPLOYEEID", "ТАБЕЛЬ", "ТАБНОМЕР", "ТАБ", "EMPLID", "ID", "ИД", "КОД", "CODE", "ПИНФЛ", "PINFL", "PIN", "ПИН", "ПЕРСОНАЛ"])

        if not fio_column or not id_column:
            found = ", ".join(str(c) for c in employees.columns) or "(колонок нет)"
            missing = []
            if not fio_column:
                missing.append("ФИО (например «ФИО», «FIO», «Ф.И.О.»)")
            if not id_column:
                missing.append("ID (например «Employee ID», «ID», «Табельный», «PIN»)")
            raise ValueError(
                "В Excel не найдены обязательные колонки: " + " и ".join(missing)
                + ". Найденные колонки: " + found
                + ". Добавьте недостающие заголовки в первую строку файла."
            )

        employees_list = employees.to_dict('records')
        total_employees = len(employees_list)

        allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}
        photo_files = [
            f for f in photos_dir.iterdir()
            if f.is_file() and f.suffix.lower() in allowed_extensions
        ]

        _log(f"[MatchingService] photos={len(photo_files)} employees={total_employees}")

        matched_dir = session_dir / "output" / "matched"
        unmatched_dir = session_dir / "output" / "unmatched"
        matched_dir.mkdir(parents=True, exist_ok=True)
        unmatched_dir.mkdir(parents=True, exist_ok=True)

        # Порог приёма совпадения. Если ИИ-проверка включена — опускаем до 70%,
        # чтобы пары 70–85% дошли до перепроверки ИИ. Если ИИ выключен — порог 78%
        # (как без ИИ, без риска ложных в зоне 70–78%).
        try:
            from backend.services import ai_verifier as _aiv
            _ai_on = _aiv.is_enabled()
        except Exception:
            _ai_on = False
        accept_floor = 70.0 if _ai_on else 78.0
        _log(f"[MatchingService] порог приёма={accept_floor:.0f}% (ИИ-проверка {'ВКЛ' if _ai_on else 'выкл'})")

        # 1) Score every (photo, employee) pair once.
        candidates: List[Tuple[float, str, Path, dict]] = []  # (score, method, photo, emp)
        for photo_file in photo_files:
            fio_photo = photo_file.stem
            for emp in employees_list:
                fio_system = str(emp[fio_column])
                # excel_fio (чистое ФИО) первым аргументом, имя файла — вторым.
                score = MatchingService.match_score(fio_system, fio_photo)
                if score >= accept_floor:
                    candidates.append((score, "fio", photo_file, emp))

        # 2) Assign greedily: highest score first. Each photo and each employee
        #    is used at most once.
        candidates.sort(key=lambda x: x[0], reverse=True)
        matched_employees: Dict[str, dict] = {}
        used_photos: set[str] = set()

        for score, method, photo_file, emp in candidates:
            emp_id = str(emp[id_column])
            if emp_id in matched_employees:
                continue
            if photo_file.name in used_photos:
                continue
            try:
                ext = photo_file.suffix
                dest_path = matched_dir / f"{emp_id}{ext}"
                shutil.copy2(photo_file, dest_path)
            except Exception as e:
                _log(f"[MatchingService] copy failed for {photo_file.name}: {e}")
                continue
            matched_employees[emp_id] = {
                "file_photo": photo_file.stem,
                "match_percent": round(score, 2),
                "action": f"output/matched/{emp_id}{ext}",
                "method": method,
                "source_photo_name": photo_file.name,
            }
            used_photos.add(photo_file.name)

        # 2.5) ИИ-перепроверка спорных совпадений (серая зона ~78–85%).
        #      Включается только при NVIDIA_API_KEY; иначе шаг пропускается.
        #      Вердикт «нет» → снимаем совпадение (фото станет несопоставленным).
        ai_enabled = False
        ai_gray_zone = 0      # сколько совпадений попало в серую зону (нагрузка на ИИ)
        ai_checked = 0        # сколько реально проверено
        ai_confirmed = 0      # ИИ подтвердил
        ai_rejected = 0       # ИИ отклонил (сняли совпадение)
        ai_undecided = 0      # все модели недоступны/неясно → оставили решение фуззи
        ai_ms_total = 0.0
        try:
            from backend.services import ai_verifier

            ai_enabled = ai_verifier.is_enabled()
            if ai_enabled:
                low = float(os.getenv("AI_VERIFY_LOW", "70"))
                high = float(os.getenv("AI_VERIFY_HIGH", "85"))
                cap = int(os.getenv("AI_VERIFY_CAP", "80"))
                id_to_fio = {str(e[id_column]): str(e[fio_column]) for e in employees_list}
                gray = [
                    (eid, d) for eid, d in matched_employees.items()
                    if low <= d["match_percent"] < high
                ]
                gray.sort(key=lambda x: x[1]["match_percent"])  # сначала самые сомнительные
                ai_gray_zone = len(gray)
                _log(
                    f"[AI] серая зона ({low:.0f}-{high:.0f}%): {ai_gray_zone} совпадений "
                    f"на проверку ИИ (всего сопоставлено {len(matched_employees)})"
                )
                if ai_gray_zone > cap:
                    _log(f"[AI] лимит {cap}: проверю самые сомнительные {cap} из {ai_gray_zone}")
                    gray = gray[:cap]
                import time as _time
                for eid, d in gray:
                    fio_excel = id_to_fio.get(eid, "")
                    photo_name = d["file_photo"]
                    t0 = _time.time()
                    verdict = ai_verifier.verify_same_person(fio_excel, photo_name)
                    dt_ms = (_time.time() - t0) * 1000.0
                    ai_ms_total += dt_ms
                    ai_checked += 1
                    tag = {True: "ПОДТВЕРДИЛ", False: "ОТКЛОНИЛ", None: "не решил"}[verdict]
                    _log(
                        f"[AI] {tag}: '{fio_excel}' ↔ файл '{photo_name}' "
                        f"(фуззи {d['match_percent']}%, {dt_ms:.0f} мс)"
                    )
                    if verdict is False:
                        used_photos.discard(d.get("source_photo_name", ""))
                        try:
                            (session_dir / d["action"]).unlink()
                        except Exception:
                            pass
                        del matched_employees[eid]
                        ai_rejected += 1
                    elif verdict is True:
                        ai_confirmed += 1
                    else:
                        ai_undecided += 1
                avg_ms = (ai_ms_total / ai_checked) if ai_checked else 0.0
                _log(
                    f"[AI] ИТОГ: проверено={ai_checked} подтверждено={ai_confirmed} "
                    f"отклонено={ai_rejected} не_решено={ai_undecided} "
                    f"(сред. {avg_ms:.0f} мс/пара, всего {ai_ms_total/1000:.1f} c)"
                )
        except Exception as exc:
            _log(f"[AI] перепроверка пропущена из-за ошибки: {exc!r}")

        # 3) Anything left over is unmatched.
        unmatched_photos: List[str] = []
        for photo_file in photo_files:
            if photo_file.name in used_photos:
                continue
            try:
                dest_path = unmatched_dir / photo_file.name
                shutil.copy2(photo_file, dest_path)
            except Exception:
                pass
            unmatched_photos.append(photo_file.stem)

        results = []
        matched_count = 0
        no_photo_count = 0
        matched_percents = []

        for emp in employees_list:
            emp_id = str(emp[id_column])
            fio_excel = str(emp[fio_column])

            if emp_id in matched_employees:
                match_data = matched_employees[emp_id]
                results.append({
                    "employee_id": emp_id,
                    "fio_excel": fio_excel,
                    "file_photo": match_data["file_photo"],
                    "match_percent": match_data["match_percent"],
                    "status": "matched",
                    "action": match_data["action"]
                })
                matched_count += 1
                matched_percents.append(match_data["match_percent"])
            else:
                results.append({
                    "employee_id": emp_id,
                    "fio_excel": fio_excel,
                    "file_photo": "",
                    "match_percent": 0,
                    "status": "no_photo",
                    "action": ""
                })
                no_photo_count += 1

        _log(f"[MatchingService] ✅ Matched: {matched_count}/{total_employees}")
        _log(f"[MatchingService] ❌ No photo: {no_photo_count}/{total_employees}")
        _log(f"[MatchingService] 📷 Unmatched photos: {len(unmatched_photos)}")

        avg_match = sum(matched_percents) / len(matched_percents) if matched_percents else 0

        return {
            "summary": {
                "total_photos": len(photo_files),
                "total_employees": total_employees,
                "matched": matched_count,
                "not_found": no_photo_count,
                "errors": len(unmatched_photos),
                "avg_match_percent": round(avg_match, 2),
                "ai_enabled": ai_enabled,
                "ai_gray_zone": ai_gray_zone,
                "ai_checked": ai_checked,
                "ai_confirmed": ai_confirmed,
                "ai_rejected": ai_rejected,
                "ai_undecided": ai_undecided
            },
            "results": results
        }