import base64
import binascii
import os
import re
import sys
import subprocess
from pathlib import Path
import chardet
from datetime import datetime
from html import escape
import xml.etree.ElementTree as ET

try:
    from xhtml2pdf import pisa
except ImportError:
    pisa = None

try:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.fonts import addMapping
except ImportError:
    pdfmetrics = None
    TTFont = None
    addMapping = None
# Путь к рабочему столу
DESKTOP_PATH = r"C:\Users\Билибин Максим\Desktop\base64 decoding"


def ensure_directory_exists():
    """Создает папку на рабочем столе, если её нет"""
    if not os.path.exists(DESKTOP_PATH):
        os.makedirs(DESKTOP_PATH)
        print(f"✅ Создана папка: {DESKTOP_PATH}")


def detect_encoding(decoded_bytes):
    """Автоматически определяет кодировку данных"""
    try:
        # Пробуем найти XML декларацию с кодировкой
        decoded_text_preview = decoded_bytes[:500].decode('latin-1', errors='ignore')

        # Ищем encoding="..." в XML
        encoding_match = re.search(r'encoding=["\']([^"\']+)["\']', decoded_text_preview)
        if encoding_match:
            declared_encoding = encoding_match.group(1)
            try:
                decoded_bytes.decode(declared_encoding)
                print(f"📌 Определена кодировка из XML: {declared_encoding}")
                return declared_encoding
            except:
                pass

        # Используем chardet для автоматического определения
        detected = chardet.detect(decoded_bytes)
        if detected and detected['encoding'] and detected['confidence'] > 0.7:
            print(f"📌 Автоопределение кодировки: {detected['encoding']} (уверенность: {detected['confidence']:.0%})")
            return detected['encoding']

        # Пробуем самые популярные кодировки по порядку
        encodings_to_try = ['utf-8', 'windows-1251', 'cp1251', 'koi8-r', 'iso-8859-5', 'utf-16']
        for enc in encodings_to_try:
            try:
                decoded_bytes.decode(enc)
                print(f"📌 Успешная кодировка: {enc}")
                return enc
            except:
                continue

        # Если ничего не подошло, возвращаем cp1251 как самое вероятное для Windows
        print("⚠️ Не удалось определить кодировку, используется cp1251")
        return 'cp1251'

    except Exception as e:
        print(f"⚠️ Ошибка определения кодировки: {e}")
        return 'cp1251'


def decode_base64_strict(base64_input):
    """Декодирует Base64 только при строгой валидации формата."""
    compact_input = "".join(base64_input.split())

    if not compact_input:
        raise ValueError("Пустая строка Base64 после удаления пробелов и переносов.")

    if len(compact_input) % 4 != 0:
        raise ValueError(
            "Длина Base64 должна быть кратна 4. Проверьте padding ('=' в конце)."
        )

    try:
        return base64.b64decode(compact_input, validate=True)
    except binascii.Error as error:
        raise ValueError(f"Некорректный Base64: {error}") from error


def ensure_pdf_converter():
    """Проверяет, что доступен конвертер HTML -> PDF."""
    global pisa, pdfmetrics, TTFont, addMapping
    if pisa is not None:
        return True

    print("📦 Установка библиотеки xhtml2pdf для сохранения в PDF...")
    exit_code = os.system(f'"{sys.executable}" -m pip install xhtml2pdf')
    if exit_code != 0:
        print("⚠️ Не удалось установить xhtml2pdf. PDF будет пропущен.")
        return False

    try:
        from xhtml2pdf import pisa as imported_pisa
        from reportlab.pdfbase import pdfmetrics as imported_pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont as imported_ttfont
        from reportlab.lib.fonts import addMapping as imported_add_mapping
        pisa = imported_pisa
        pdfmetrics = imported_pdfmetrics
        TTFont = imported_ttfont
        addMapping = imported_add_mapping
        return True
    except ImportError:
        print("⚠️ xhtml2pdf недоступен после установки. PDF будет пропущен.")
        return False


def save_pdf_from_html(html_content, pdf_full_path):
    """Сохраняет PDF из HTML-контента. Возвращает (успех, сообщение)."""
    if not ensure_pdf_converter():
        return False, "Конвертер PDF недоступен"

    def pdf_link_callback(uri, _rel):
        """Преобразует URI ресурсов в локальные пути для xhtml2pdf."""
        if uri.startswith("file:///"):
            return uri.replace("file:///", "", 1).replace("/", os.sep)
        if re.match(r"^[a-zA-Z]:[\\/]", uri):
            return uri
        return uri

    temp_pdf_path = f"{pdf_full_path}.tmp"
    if os.path.exists(temp_pdf_path):
        os.remove(temp_pdf_path)

    try:
        with open(temp_pdf_path, "wb") as pdf_file:
            result = pisa.CreatePDF(
                html_content,
                dest=pdf_file,
                encoding="utf-8",
                link_callback=pdf_link_callback,
            )
        if result.err:
            if os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)
            return False, "Ошибка конвертации HTML в PDF"
        if not os.path.exists(temp_pdf_path) or os.path.getsize(temp_pdf_path) == 0:
            if os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)
            return False, "PDF не был создан (пустой файл)"
        os.replace(temp_pdf_path, pdf_full_path)
        return True, "PDF сохранен"
    except Exception as error:
        if os.path.exists(temp_pdf_path):
            os.remove(temp_pdf_path)
        return False, f"Ошибка записи PDF: {error}"


def find_browser_for_pdf():
    """Ищет установленный Chromium-браузер для печати PDF."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return None


def save_pdf_via_browser(html_full_path, pdf_full_path):
    """
    Создает PDF через headless браузер (Edge/Chrome).
    Возвращает (успех, сообщение).
    """
    browser_path = find_browser_for_pdf()
    if not browser_path:
        return False, "Браузер Edge/Chrome не найден"

    temp_pdf_path = f"{pdf_full_path}.tmp"
    if os.path.exists(temp_pdf_path):
        os.remove(temp_pdf_path)

    html_uri = Path(html_full_path).resolve().as_uri()
    command = [
        browser_path,
        "--headless=new",
        "--disable-gpu",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={temp_pdf_path}",
        "--no-pdf-header-footer",
        html_uri,
    ]

    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if completed.returncode != 0:
            if os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)
            details = (completed.stderr or completed.stdout or "").strip()
            details = details[:300] if details else "неизвестная ошибка браузера"
            return False, f"Ошибка браузерной генерации PDF: {details}"

        if not os.path.exists(temp_pdf_path) or os.path.getsize(temp_pdf_path) == 0:
            if os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)
            return False, "Браузер не создал PDF (пустой файл)"

        os.replace(temp_pdf_path, pdf_full_path)
        return True, f"PDF создан через {os.path.basename(browser_path)}"
    except Exception as error:
        if os.path.exists(temp_pdf_path):
            os.remove(temp_pdf_path)
        return False, f"Ошибка запуска браузера: {error}"


def build_pdf_font_setup():
    """
    Регистрирует системный шрифт с кириллицей для xhtml2pdf/reportlab.
    Возвращает (font-family для CSS, сообщение для лога).
    """
    if not ensure_pdf_converter():
        return '"Times New Roman", Times, serif', "PDF-конвертер недоступен"

    if not (pdfmetrics and TTFont):
        return '"Times New Roman", Times, serif', "ReportLab недоступен"

    font_families = [
        {
            "name": "PdfArial",
            "normal": r"C:\Windows\Fonts\arial.ttf",
            "bold": r"C:\Windows\Fonts\arialbd.ttf",
            "italic": r"C:\Windows\Fonts\ariali.ttf",
            "bold_italic": r"C:\Windows\Fonts\arialbi.ttf",
        },
        {
            "name": "PdfTahoma",
            "normal": r"C:\Windows\Fonts\tahoma.ttf",
            "bold": r"C:\Windows\Fonts\tahomabd.ttf",
            "italic": r"C:\Windows\Fonts\tahoma.ttf",
            "bold_italic": r"C:\Windows\Fonts\tahomabd.ttf",
        },
    ]

    for family in font_families:
        if not (os.path.exists(family["normal"]) and os.path.exists(family["bold"])):
            continue

        family_name = family["name"]
        normal_name = family_name
        bold_name = f"{family_name}-Bold"
        italic_name = f"{family_name}-Italic"
        bold_italic_name = f"{family_name}-BoldItalic"

        try:
            pdfmetrics.registerFont(TTFont(normal_name, family["normal"]))
            pdfmetrics.registerFont(TTFont(bold_name, family["bold"]))
            if os.path.exists(family["italic"]):
                pdfmetrics.registerFont(TTFont(italic_name, family["italic"]))
            else:
                italic_name = normal_name
            if os.path.exists(family["bold_italic"]):
                pdfmetrics.registerFont(TTFont(bold_italic_name, family["bold_italic"]))
            else:
                bold_italic_name = bold_name
            if addMapping:
                addMapping(normal_name, 0, 0, normal_name)
                addMapping(normal_name, 1, 0, bold_name)
                addMapping(normal_name, 0, 1, italic_name)
                addMapping(normal_name, 1, 1, bold_italic_name)
            return f"'{normal_name}', sans-serif", f"Используется шрифт {normal_name}"
        except Exception as error:
            continue

    # Fallback: PDF может показать квадраты, если нет подходящего системного TTF.
    return '"Times New Roman", Times, serif', "Подходящий TTF не найден"


def local_name(tag_name):
    if "}" in tag_name:
        return tag_name.split("}", 1)[1]
    return tag_name


def find_child_by_local(parent, child_name):
    for child in list(parent):
        if local_name(child.tag) == child_name:
            return child
    return None


def find_path_by_local(parent, path_parts):
    current = parent
    for part in path_parts:
        if current is None:
            return None
        current = find_child_by_local(current, part)
    return current


def get_node_text(node):
    if node is None:
        return ""
    text = "".join(node.itertext()).strip()
    return " ".join(text.split())


def format_hl7_datetime(value):
    if not value:
        return "-"
    value = value.strip()
    try:
        if len(value) >= 17 and ("+" in value or "-" in value[8:]):
            dt = datetime.strptime(value[:17], "%Y%m%d%H%M%z")
            return dt.strftime("%d.%m.%Y %H:%M")
        if len(value) >= 14:
            dt = datetime.strptime(value[:14], "%Y%m%d%H%M%S")
            return dt.strftime("%d.%m.%Y %H:%M:%S")
        if len(value) >= 12:
            dt = datetime.strptime(value[:12], "%Y%m%d%H%M")
            return dt.strftime("%d.%m.%Y %H:%M")
        if len(value) >= 8:
            dt = datetime.strptime(value[:8], "%Y%m%d")
            return dt.strftime("%d.%m.%Y")
    except ValueError:
        return value
    return value


def get_gender_ru(gender_code):
    mapping = {
        "M": "Мужской",
        "F": "Женский",
        "1": "Мужской",
        "2": "Женский",
    }
    return mapping.get(gender_code, gender_code or "-")


def calculate_age_from_birth(birth_hl7):
    if not birth_hl7 or len(birth_hl7) < 8:
        return "-"
    try:
        birth = datetime.strptime(birth_hl7[:8], "%Y%m%d").date()
        today = datetime.now().date()
        age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        return str(age)
    except ValueError:
        return "-"


def get_observation_value(observation):
    value_node = find_child_by_local(observation, "value")
    if value_node is None:
        return "-"

    value_attr = value_node.attrib.get("value")
    unit_attr = value_node.attrib.get("unit")
    if value_attr and unit_attr:
        return f"{value_attr} {unit_attr}"
    if value_attr:
        return value_attr
    text_value = get_node_text(value_node)
    return text_value or "-"


def get_observation_value_parts(observation):
    value_node = find_child_by_local(observation, "value")
    if value_node is None:
        return "-", "-"

    value_attr = (value_node.attrib.get("value") or "").strip()
    unit_attr = (value_node.attrib.get("unit") or "").strip()

    if value_attr:
        return value_attr, (unit_attr or "-")

    text_value = get_node_text(value_node)
    return (text_value or "-"), (unit_attr or "-")


def get_reference_range(observation):
    ref = find_path_by_local(observation, ["referenceRange", "observationRange"])
    if ref is None:
        return "-"

    text_node = find_child_by_local(ref, "text")
    if text_node is not None:
        text_value = get_node_text(text_node)
        if text_value:
            return text_value

    low = find_child_by_local(find_child_by_local(ref, "value"), "low")
    high = find_child_by_local(find_child_by_local(ref, "value"), "high")
    low_value = low.attrib.get("value") if low is not None else None
    high_value = high.attrib.get("value") if high is not None else None
    if low_value and high_value:
        return f"{low_value} - {high_value}"
    return "-"


def dedupe_preserve(items):
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def extract_direction_number(root):
    for node in root.iter():
        if local_name(node.tag) != "desc":
            continue
        text = get_node_text(node)
        match = re.search(r"\b(\d{6,})\b", text)
        if match:
            return match.group(1)
    return "-"


def extract_specimen_number(root):
    candidates = []
    for node in root.iter():
        if local_name(node.tag) != "id":
            continue
        ext = (node.attrib.get("extension") or "").strip()
        if re.fullmatch(r"\d{2,4}", ext):
            candidates.append(ext)

    if not candidates:
        return "-"
    return candidates[0]


def extract_biomaterials(root):
    materials = []
    for node in root.iter():
        if local_name(node.tag) != "specimenPlayingEntity":
            continue
        code = find_child_by_local(node, "code")
        if code is None:
            continue
        display_name = (code.attrib.get("displayName") or "").strip()
        if display_name:
            materials.append(display_name)
    return dedupe_preserve(materials)


def extract_sources(root):
    sources = []
    for node in root.iter():
        if local_name(node.tag) != "id":
            continue
        root_id = node.attrib.get("root", "")
        extension = (node.attrib.get("extension") or "").strip()
        if not root_id.endswith(".67"):
            continue
        if not extension:
            continue
        if re.search(r"[A-Za-zА-Яа-я]", extension):
            sources.append(extension)
    return dedupe_preserve(sources)


def extract_order_datetime(root):
    values = []
    for node in root.iter():
        if local_name(node.tag) != "effectiveTime":
            continue
        value = (node.attrib.get("value") or "").strip()
        if not value:
            continue
        if re.match(r"^\d{12,}", value):
            values.append(value)

    if not values:
        return "-"
    return format_hl7_datetime(min(values))


def extract_results_title(root):
    for node in root.iter():
        if local_name(node.tag) != "code":
            continue
        display_name = (node.attrib.get("displayName") or "").strip()
        if display_name and "анализ" in display_name.lower():
            return display_name
    return "Результаты проведенных исследований"


def get_interpretation_style(observation):
    """Возвращает CSS-класс и метку отклонения по interpretationCode."""
    interpretation_node = find_child_by_local(observation, "interpretationCode")
    if interpretation_node is None:
        return "", ""

    code = (interpretation_node.attrib.get("code") or "").strip().upper()
    display_name = (interpretation_node.attrib.get("displayName") or "").strip().lower()

    if code in {"HH", "LL"}:
        return "abnormal-critical", code
    if code in {"H"}:
        return "abnormal-high", code
    if code in {"L"}:
        return "abnormal-low", code
    if code in {"A", "ABN", "AA", "POS"}:
        return "abnormal-generic", code

    if "крит" in display_name:
        return "abnormal-critical", "!"
    if "выс" in display_name:
        return "abnormal-high", "H"
    if "низ" in display_name:
        return "abnormal-low", "L"

    return "", (code if code and code != "N" else "")


def normalize_test_name(text):
    if not text:
        return ""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[^a-zа-я0-9]+", " ", text)
    return " ".join(text.split())


def build_interpretation_entries(root):
    """Собирает карту интерпретаций из observation для подсветки narrative-таблиц."""
    entries = []
    for node in root.iter():
        if local_name(node.tag) != "observation":
            continue

        code_node = find_child_by_local(node, "code")
        if code_node is None:
            continue

        test_name = (
            code_node.attrib.get("displayName")
            or code_node.attrib.get("code")
            or ""
        ).strip()
        if not test_name:
            continue

        interpretation_class, interpretation_mark = get_interpretation_style(node)
        if not interpretation_class and not interpretation_mark:
            continue

        normalized = normalize_test_name(test_name)
        if not normalized:
            continue

        entries.append(
            {
                "name": test_name,
                "normalized": normalized,
                "class": interpretation_class,
                "mark": interpretation_mark,
            }
        )
    return entries


def find_interpretation_for_test(test_name, interpretation_entries):
    if not interpretation_entries:
        return "", ""

    normalized = normalize_test_name(test_name)
    if not normalized:
        return "", ""

    for entry in interpretation_entries:
        if normalized == entry["normalized"]:
            return entry["class"], entry["mark"]

    for entry in interpretation_entries:
        entry_norm = entry["normalized"]
        min_len = min(len(normalized), len(entry_norm))
        if min_len < 5:
            continue
        if normalized in entry_norm or entry_norm in normalized:
            return entry["class"], entry["mark"]

    return "", ""


def build_results_table_from_root(root):
    rows = []
    for node in root.iter():
        if local_name(node.tag) != "observation":
            continue
        code_node = find_child_by_local(node, "code")
        if code_node is None:
            continue
        test_name = (
            code_node.attrib.get("displayName")
            or code_node.attrib.get("code")
            or ""
        ).strip()
        if not test_name:
            continue
        value, unit = get_observation_value_parts(node)
        reference = get_reference_range(node)
        interpretation_class, interpretation_mark = get_interpretation_style(node)
        rows.append((test_name, value, unit, reference, interpretation_class, interpretation_mark))

    rows = dedupe_preserve(rows)
    if not rows:
        return ""

    table_rows = []
    for test_name, value, unit, reference, interpretation_class, interpretation_mark in rows:
        row_class = f' class="{interpretation_class}"' if interpretation_class else ""
        mark_suffix = f" ({interpretation_mark})" if interpretation_mark and interpretation_mark != "N" else ""
        table_rows.append(
            f"<tr{row_class}>"
            f"<td>{escape(test_name)}</td>"
            f'<td class="result-value">{escape(value + mark_suffix)}</td>'
            f"<td>{escape(unit)}</td>"
            f"<td>{escape(reference)}</td>"
            "</tr>"
        )

    return (
        '<table class="report-table">'
        "<thead><tr><th>Наименование теста</th><th>Результат</th><th>Ед.изм.</th><th>Норма</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody>"
        "</table>"
    )


def build_observation_table(section):
    rows = []
    for node in section.iter():
        if local_name(node.tag) != "observation":
            continue

        code_node = find_child_by_local(node, "code")
        test_name = "-"
        if code_node is not None:
            test_name = (
                code_node.attrib.get("displayName")
                or code_node.attrib.get("code")
                or "-"
            )

        value = get_observation_value(node)
        reference = get_reference_range(node)
        rows.append((test_name, value, reference))

    if not rows:
        return ""

    table_rows = []
    for test_name, value, reference in rows:
        table_rows.append(
            "<tr>"
            f"<td>{escape(test_name)}</td>"
            f"<td>{escape(value)}</td>"
            "<td>-</td>"
            f"<td>{escape(reference)}</td>"
            "</tr>"
        )

    return (
        '<table class="report-table">'
        "<thead><tr><th>Наименование теста</th><th>Результат</th><th>Ед.изм.</th><th>Норма</th></tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody>"
        "</table>"
    )


def render_narrative_node(elem):
    tag = local_name(elem.tag).lower()
    tag_mapping = {
        "table": "table",
        "colgroup": "colgroup",
        "col": "col",
        "thead": "thead",
        "tbody": "tbody",
        "tfoot": "tfoot",
        "tr": "tr",
        "th": "th",
        "td": "td",
        "br": "br",
        "paragraph": "p",
        "p": "p",
        "list": "ul",
        "item": "li",
        "content": "span",
        "sup": "sup",
        "sub": "sub",
        "bold": "strong",
        "b": "strong",
        "strong": "strong",
        "italic": "em",
        "i": "em",
        "underline": "span",
        "u": "span",
    }
    html_tag = tag_mapping.get(tag, "div")

    attrs = []
    inline_styles = []
    for attr_name in ("colspan", "rowspan", "align", "width"):
        if attr_name in elem.attrib:
            attrs.append(f' {attr_name}="{escape(elem.attrib[attr_name], quote=True)}"')

    style_code_value = (elem.attrib.get("styleCode") or "").strip().lower()
    if style_code_value:
        style_tokens = [token for token in re.split(r"[,\s;]+", style_code_value) if token]
        if any(token in ("bold", "b") for token in style_tokens):
            inline_styles.append("font-weight:700")
        if any(token in ("italic", "i") for token in style_tokens):
            inline_styles.append("font-style:italic")
        if any(token in ("underline", "u") for token in style_tokens):
            inline_styles.append("text-decoration:underline")

    # Часто в CDA "underline" задается как отдельный тег.
    if tag in ("underline", "u"):
        inline_styles.append("text-decoration:underline")

    if html_tag == "table":
        attrs.append(' class="report-table"')
    if html_tag == "col":
        inline_styles.append("width:auto")

    if inline_styles:
        unique_styles = []
        for style in inline_styles:
            if style not in unique_styles:
                unique_styles.append(style)
        attrs.append(f' style="{"; ".join(unique_styles)}"')
    attrs_text = "".join(attrs)

    if html_tag in ("br", "col"):
        return f"<{html_tag}{attrs_text}>"

    parts = [f"<{html_tag}{attrs_text}>"]
    if elem.text:
        parts.append(escape(elem.text))
    for child in list(elem):
        parts.append(render_narrative_node(child))
        if child.tail:
            parts.append(escape(child.tail))
    parts.append(f"</{html_tag}>")
    return "".join(parts)


def render_narrative_node_with_interpretation(elem, interpretation_entries):
    """
    Рендерит narrative-узел с сохранением styleCode и подсветкой строк по interpretationCode.
    """
    if local_name(elem.tag).lower() == "tr":
        children = list(elem)
        cell_nodes = [child for child in children if local_name(child.tag).lower() in ("td", "th")]
        has_data_cells = bool(cell_nodes) and all(local_name(c.tag).lower() == "td" for c in cell_nodes)

        attrs = []
        if has_data_cells and cell_nodes:
            first_cell_text = get_node_text(cell_nodes[0])
            row_class, _ = find_interpretation_for_test(first_cell_text, interpretation_entries)
            if row_class:
                attrs.append(f' class="{row_class}"')

        style_code_value = (elem.attrib.get("styleCode") or "").strip().lower()
        if style_code_value:
            style_tokens = [token for token in re.split(r"[,\s;]+", style_code_value) if token]
            inline_styles = []
            if any(token in ("bold", "b") for token in style_tokens):
                inline_styles.append("font-weight:700")
            if any(token in ("italic", "i") for token in style_tokens):
                inline_styles.append("font-style:italic")
            if any(token in ("underline", "u") for token in style_tokens):
                inline_styles.append("text-decoration:underline")
            if inline_styles:
                attrs.append(f' style="{"; ".join(inline_styles)}"')

        row_parts = [f"<tr{''.join(attrs)}>"]
        for child in children:
            row_parts.append(render_narrative_node_with_interpretation(child, interpretation_entries))
            if child.tail:
                row_parts.append(escape(child.tail))
        row_parts.append("</tr>")
        return "".join(row_parts)

    tag = local_name(elem.tag).lower()
    tag_mapping = {
        "table": "table",
        "colgroup": "colgroup",
        "col": "col",
        "thead": "thead",
        "tbody": "tbody",
        "tfoot": "tfoot",
        "tr": "tr",
        "th": "th",
        "td": "td",
        "br": "br",
        "paragraph": "p",
        "p": "p",
        "list": "ul",
        "item": "li",
        "content": "span",
        "sup": "sup",
        "sub": "sub",
        "bold": "strong",
        "b": "strong",
        "strong": "strong",
        "italic": "em",
        "i": "em",
        "underline": "span",
        "u": "span",
    }
    html_tag = tag_mapping.get(tag, "div")

    attrs = []
    inline_styles = []
    for attr_name in ("colspan", "rowspan", "align", "width"):
        if attr_name in elem.attrib:
            attrs.append(f' {attr_name}="{escape(elem.attrib[attr_name], quote=True)}"')

    style_code_value = (elem.attrib.get("styleCode") or "").strip().lower()
    if style_code_value:
        style_tokens = [token for token in re.split(r"[,\s;]+", style_code_value) if token]
        if any(token in ("bold", "b") for token in style_tokens):
            inline_styles.append("font-weight:700")
        if any(token in ("italic", "i") for token in style_tokens):
            inline_styles.append("font-style:italic")
        if any(token in ("underline", "u") for token in style_tokens):
            inline_styles.append("text-decoration:underline")

    if tag in ("underline", "u"):
        inline_styles.append("text-decoration:underline")

    if html_tag == "table":
        attrs.append(' class="report-table"')
    if html_tag == "col":
        inline_styles.append("width:auto")

    if inline_styles:
        unique_styles = []
        for style in inline_styles:
            if style not in unique_styles:
                unique_styles.append(style)
        attrs.append(f' style="{"; ".join(unique_styles)}"')

    attrs_text = "".join(attrs)

    if html_tag in ("br", "col"):
        return f"<{html_tag}{attrs_text}>"

    parts = [f"<{html_tag}{attrs_text}>"]
    if elem.text:
        parts.append(escape(elem.text))
    for child in list(elem):
        parts.append(render_narrative_node_with_interpretation(child, interpretation_entries))
        if child.tail:
            parts.append(escape(child.tail))
    parts.append(f"</{html_tag}>")
    return "".join(parts)


def build_section_html(section):
    title = get_node_text(find_child_by_local(section, "title")) or "Раздел"
    text_node = find_child_by_local(section, "text")

    if text_node is not None and len(list(text_node)) > 0:
        narrative_html = "".join(render_narrative_node(child) for child in list(text_node))
    else:
        narrative_html = ""

    if not narrative_html:
        narrative_html = build_observation_table(section)

    if not narrative_html and text_node is not None:
        narrative_html = f'<p class="muted">{escape(get_node_text(text_node))}</p>'

    if not narrative_html:
        return ""

    return (
        '<section class="report-section">'
        f"<h2>{escape(title)}</h2>"
        f"{narrative_html}"
        "</section>"
    )


def build_results_section_from_cda(root):
    """
    Возвращает секцию результатов из narrative CDA (наиболее близко к PDF-образцу).
    Если подходящая секция не найдена, возвращает ("", "").
    """
    candidate_sections = []
    for node in root.iter():
        if local_name(node.tag) != "section":
            continue
        title = get_node_text(find_child_by_local(node, "title"))
        text_node = find_child_by_local(node, "text")
        has_table = text_node is not None and any(
            local_name(child.tag).lower() == "table" for child in list(text_node)
        )
        if not has_table:
            continue
        headers = []
        for subnode in text_node.iter():
            if local_name(subnode.tag).lower() == "th":
                header_text = get_node_text(subnode)
                if header_text:
                    headers.append(header_text.lower())
        candidate_sections.append((title, node, headers))

    if not candidate_sections:
        return "", ""

    prioritized = None
    best_score = -10**9
    for title, section, headers in candidate_sections:
        title_lower = title.lower()
        headers_joined = " | ".join(headers)

        score = 0
        if "результ" in title_lower:
            score += 120
        if "анализ" in title_lower:
            score += 60
        if "показател" in headers_joined:
            score += 90
        if "значен" in headers_joined:
            score += 70
        if "единиц" in headers_joined:
            score += 60
        if "референт" in headers_joined or "норм" in headers_joined:
            score += 70
        if "комментар" in headers_joined:
            score += 20

        # Штрафы за служебные таблицы.
        if "материал" in title_lower or "материал" in headers_joined:
            score -= 120
        if "услуг" in title_lower or "услуг" in headers_joined:
            score -= 100
        if "дата и время" in headers_joined:
            score -= 80

        if score > best_score:
            best_score = score
            prioritized = (title, section)

    title, section = prioritized if prioritized else (candidate_sections[0][0], candidate_sections[0][1])
    text_node = find_child_by_local(section, "text")
    if text_node is None:
        return "", ""

    prune_empty_comment_columns(text_node)
    interpretation_entries = build_interpretation_entries(root)
    narrative_html = "".join(
        render_narrative_node_with_interpretation(child, interpretation_entries)
        for child in list(text_node)
    )
    if not narrative_html:
        return "", ""

    return title or "Результаты проведенных исследований", narrative_html


def prune_empty_comment_columns(text_node):
    """
    Удаляет колонку "Комментарий" из narrative-таблиц,
    если в ней нет ни одного непустого значения.
    """
    if text_node is None:
        return

    for table in [n for n in text_node.iter() if local_name(n.tag).lower() == "table"]:
        rows = [n for n in table.iter() if local_name(n.tag).lower() == "tr"]
        if not rows:
            continue

        comment_index = None
        for row in rows:
            headers = [c for c in list(row) if local_name(c.tag).lower() in ("th", "td")]
            for idx, cell in enumerate(headers):
                cell_text = get_node_text(cell).lower()
                if "комментар" in cell_text:
                    comment_index = idx
                    break
            if comment_index is not None:
                break

        if comment_index is None:
            continue

        has_non_empty_comment = False
        for row in rows:
            cells = [c for c in list(row) if local_name(c.tag).lower() in ("th", "td")]
            td_cells = [c for c in list(row) if local_name(c.tag).lower() == "td"]
            # Проверяем только строки с данными, а не заголовки.
            if not td_cells:
                continue
            if comment_index >= len(cells):
                continue
            value = get_node_text(cells[comment_index]).strip()
            if value:
                has_non_empty_comment = True
                break

        if has_non_empty_comment:
            continue

        for row in rows:
            row_children = list(row)
            cell_positions = [i for i, c in enumerate(row_children) if local_name(c.tag).lower() in ("th", "td")]
            if comment_index >= len(cell_positions):
                continue
            remove_pos = cell_positions[comment_index]
            row.remove(row_children[remove_pos])


def collect_additional_sections(root):
    """
    Возвращает дополнительные секции CDA (примечание/подпись/заключение),
    которые нужно показать после основной таблицы результатов.
    """
    sections = []
    seen_titles = set()
    for node in root.iter():
        if local_name(node.tag) != "section":
            continue
        title = get_node_text(find_child_by_local(node, "title"))
        title_lower = title.lower()
        text_node = find_child_by_local(node, "text")
        text_lower = get_node_text(text_node).lower() if text_node is not None else ""

        include = False
        if "примеч" in title_lower or "заключ" in title_lower:
            include = True
        if "подпис" in title_lower or "электронной подписью" in text_lower:
            include = True
        if "исполнитель" in text_lower and ("дата выполнен" in text_lower or "документ подписан" in text_lower):
            include = True

        # Отсекаем секции, которые уже выводятся в шапке или не относятся к финальной части.
        if "результ" in title_lower or "материал" in title_lower or "услуг" in title_lower:
            include = False if not ("примеч" in title_lower or "подпис" in title_lower) else include

        if include:
            key = title_lower or text_lower[:120]
            if key in seen_titles:
                continue
            seen_titles.add(key)
            sections.append(node)

    return sections


def build_document_html_from_xml(decoded_text):
    """Строит человекочитаемый HTML-отчет из HL7 ClinicalDocument (если возможно)."""
    try:
        root = ET.fromstring(decoded_text)
    except ET.ParseError:
        return "", "Не удалось распознать XML как документ отчета"

    if local_name(root.tag) != "ClinicalDocument":
        return "", "XML не является ClinicalDocument, показан исходный XML"

    patient_name = get_node_text(
        find_path_by_local(root, ["recordTarget", "patientRole", "patient", "name"])
    ) or "-"
    birth_raw = ""
    birth_node = find_path_by_local(root, ["recordTarget", "patientRole", "patient", "birthTime"])
    if birth_node is not None:
        birth_raw = birth_node.attrib.get("value", "")
    gender_code_node = find_path_by_local(
        root, ["recordTarget", "patientRole", "patient", "administrativeGenderCode"]
    )
    gender_code = gender_code_node.attrib.get("code") if gender_code_node is not None else ""
    org_name = get_node_text(
        find_path_by_local(
            root,
            ["custodian", "assignedCustodian", "representedCustodianOrganization", "name"],
        )
    ) or "-"
    referrer = get_node_text(
        find_path_by_local(root, ["recordTarget", "patientRole", "providerOrganization", "name"])
    ) or org_name
    doctor = get_node_text(
        find_path_by_local(root, ["author", "assignedAuthor", "assignedPerson", "name"])
    ) or "-"
    department = get_node_text(
        find_path_by_local(root, ["author", "assignedAuthor", "representedOrganization", "name"])
    ) or "-"
    address = get_node_text(find_path_by_local(root, ["recordTarget", "patientRole", "addr"])) or "-"
    order_time = extract_order_datetime(root)
    biomaterials = extract_biomaterials(root)
    sources = extract_sources(root)
    direction_number = extract_direction_number(root)
    specimen_number = extract_specimen_number(root)
    interpretation_entries = build_interpretation_entries(root)
    results_title, results_table_html = build_results_section_from_cda(root)
    if not results_table_html:
        # Фолбэк, если в CDA нет готовой narrative-таблицы.
        results_title = extract_results_title(root)
        results_table_html = build_results_table_from_root(root)

    if not results_table_html:
        return "", "В ClinicalDocument не найдены результаты исследований"

    additional_sections = collect_additional_sections(root)
    additional_sections_html = []
    for section in additional_sections:
        title = get_node_text(find_child_by_local(section, "title")) or "Дополнительная информация"
        text_node = find_child_by_local(section, "text")
        if text_node is not None and len(list(text_node)) > 0:
            section_html = "".join(
                render_narrative_node_with_interpretation(child, interpretation_entries)
                for child in list(text_node)
            )
        elif text_node is not None:
            section_html = f'<p class="muted">{escape(get_node_text(text_node))}</p>'
        else:
            section_html = ""
        if section_html:
            additional_sections_html.append(
                f'<section class="report-section"><h2>{escape(title)}</h2>{section_html}</section>'
            )

    content = (
        '<article class="medical-report">'
        f'<header class="report-header"><div class="clinic">{escape(org_name)}</div>'
        f'<h1 class="report-title">{escape(patient_name)}</h1>'
        '<div class="header-meta">'
        '<div class="meta-main">'
        '<div class="meta-row patient-row">'
        f'<div><span class="meta-label">Пол:</span><br><strong>{escape(get_gender_ru(gender_code))}</strong></div>'
        f'<div><span class="meta-label">Дата рождения:</span><br><strong>{escape(format_hl7_datetime(birth_raw))}</strong></div>'
        f'<div><span class="meta-label">Возраст:</span><br><strong>{escape(calculate_age_from_birth(birth_raw))}</strong></div>'
        "</div>"
        "</div>"
        '<div class="meta-right">'
        f'<div><span class="meta-label">Номер пробы:</span><br><strong>{escape(specimen_number)}</strong></div>'
        f'<div><span class="meta-label">Направление:</span><br><strong>{escape(direction_number)}</strong></div>'
        "</div>"
        "</div>"
        "</header>"
        '<div class="details-lines">'
        f'<div class="detail-line"><span class="detail-label">Направитель:</span> {escape(referrer)}</div>'
        f'<div class="detail-line"><span class="detail-label">Дата заказа:</span> {escape(order_time)}</div>'
        f'<div class="detail-line"><span class="detail-label">Место жительства:</span> {escape(address)}</div>'
        f'<div class="detail-line"><span class="detail-label">Биоматериалы:</span> {escape(", ".join(biomaterials) if biomaterials else "-")}</div>'
        f'<div class="detail-line"><span class="detail-label">Источник:</span> {escape(", ".join(sources) if sources else "-")}</div>'
        f'<div class="detail-line"><span class="detail-label">Врач, направивший:</span> {escape(doctor)}</div>'
        f'<div class="detail-line"><span class="detail-label">Отделение:</span> {escape(department)}</div>'
        f'<div class="detail-line"><span class="detail-label">Адрес отделения:</span> {escape(address)}</div>'
        "</div>"
        f'<section class="report-section"><h2>{escape(results_title)}</h2>{results_table_html}</section>'
        f"{''.join(additional_sections_html)}"
        "</article>"
    )
    return content, "Сформирован бланк ClinicalDocument (без повторов)"


def decode_base64_to_html():
    """
    Запрашивает Base64 строку, декодирует с правильной кодировкой в XML, преобразует в HTML
    """
    print("=" * 60)
    print("Декодировщик Base64 → XML → HTML (с автоопределением кодировки)")
    print("=" * 60)

    # Создаем папку на рабочем столе
    ensure_directory_exists()

    # Запрашиваем Base64 строку
    base64_input = input("\n📝 Введите текст в формате Base64: ").strip()

    if not base64_input:
        print("❌ Ошибка: Пустая строка!")
        return None

    try:
        print("🔄 Декодирование Base64 (строгая валидация)...")
        # Декодируем Base64 в байты только при строгом соответствии формату
        decoded_bytes = decode_base64_strict(base64_input)

        # Определяем правильную кодировку
        print("🔍 Определение кодировки...")
        encoding = detect_encoding(decoded_bytes)

        # Декодируем байты в текст с правильной кодировкой
        decoded_text = decoded_bytes.decode(encoding)

        # Показываем первые 500 символов для проверки
        print("\n" + "=" * 60)
        print("📄 PREVIEW декодированных данных (первые 500 символов):")
        print("=" * 60)
        print(decoded_text[:500])
        if len(decoded_text) > 500:
            print(f"\n... и ещё {len(decoded_text) - 500} символов")
        print("=" * 60)

        # Спрашиваем, всё ли правильно отображается
        correct = input("\n✅ Всё ли правильно отображается? (да/нет, по умолчанию да): ").strip().lower()

        if correct == 'нет' or correct == 'no' or correct == 'n':
            print("\n🔄 Пробуем другие кодировки вручную...")
            print("Доступные кодировки: utf-8, windows-1251, koi8-r, iso-8859-5")
            manual_encoding = input("Введите кодировку: ").strip()
            try:
                decoded_text = decoded_bytes.decode(manual_encoding)
                print(f"✅ Применена кодировка: {manual_encoding}")
            except Exception as e:
                print(f"❌ Ошибка с кодировкой {manual_encoding}: {e}")
                return None

        # Пытаемся собрать человекочитаемый отчет из XML
        print("\n🔄 Преобразование в HTML...")
        rendered_document_html, render_status = build_document_html_from_xml(decoded_text)
        if rendered_document_html:
            report_html = rendered_document_html
        else:
            report_html = f'<pre class="xml-fallback">{escape(decoded_text)}</pre>'

        # Автоматически формируем имя файла: decod_17.04.2026_13.08
        filename = f"decod_{datetime.now().strftime('%d.%m.%Y_%H.%M')}"
        html_filename = f"{filename}.html"
        pdf_filename = f"{filename}.pdf"

        # Сохраняем как HTML
        html_full_path = os.path.join(DESKTOP_PATH, html_filename)
        pdf_full_path = os.path.join(DESKTOP_PATH, pdf_filename)

        # Создаем HTML с видом отчета
        body_font_family, pdf_font_message = build_pdf_font_setup()
        html_content = f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Декодированный XML - {filename}</title>
    <style>
        body {{
            font-family: {body_font_family};
            margin: 0;
            background-color: #ffffff;
        }}
        .container {{
            max-width: 1000px;
            margin: 0 auto;
            background: white;
            padding: 16px 24px;
        }}
        h1 {{
            margin: 0;
        }}
        .medical-report {{
            color: #111;
            font-size: 15px;
        }}
        .report-header {{
            border-bottom: 1px solid #bdbdbd;
            margin-bottom: 10px;
            padding-bottom: 8px;
        }}
        .clinic {{
            text-align: center;
            font-size: 22px;
            font-weight: 700;
            letter-spacing: 0.2px;
            text-transform: uppercase;
        }}
        .report-title {{
            margin-top: 4px;
            font-size: 28px;
            text-align: center;
            text-transform: uppercase;
            line-height: 1.15;
        }}
        .header-meta {{
            margin-top: 8px;
            display: grid;
            grid-template-columns: 1fr 170px;
            gap: 8px 18px;
            align-items: start;
        }}
        .meta-main {{
            min-width: 0;
        }}
        .patient-row {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 8px 12px;
            font-size: 16px;
        }}
        .meta-right {{
            font-size: 18px;
            line-height: 1.3;
            text-align: left;
        }}
        .meta-right > div + div {{
            margin-top: 6px;
        }}
        .meta-label {{
            font-size: 15px;
            font-weight: 700;
        }}
        .details-lines {{
            margin-top: 6px;
            border-top: 1px solid #bdbdbd;
        }}
        .detail-line {{
            border-bottom: 1px solid #bdbdbd;
            padding: 2px 0;
            font-size: 16px;
        }}
        .detail-label {{
            font-weight: 700;
        }}
        .report-section {{
            margin: 10px 0 6px;
        }}
        .report-section h2 {{
            font-size: 18px;
            margin: 0 0 4px;
            text-align: center;
            font-weight: 700;
            line-height: 1.1;
        }}
        .report-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 15px;
            margin: 2px 0;
        }}
        .report-table th,
        .report-table td {{
            border: 0.8px solid #bcbcbc;
            padding: 2px 6px;
            vertical-align: top;
            line-height: 1.12;
        }}
        .report-table th {{
            background: #e9e9e9;
            text-align: left;
            font-weight: 700;
            line-height: 1.08;
        }}
        .report-table td {{
            white-space: nowrap;
            line-height: 1.1;
        }}
        .report-table td:first-child {{
            white-space: normal;
        }}
        .report-table p {{
            margin: 0;
        }}
        .report-table .result-value {{
            font-weight: 600;
        }}
        .report-table tr.abnormal-high td {{
            color: #b00020;
            font-weight: 700;
            background-color: #fff1f1;
        }}
        .report-table tr.abnormal-low td {{
            color: #0b5394;
            font-weight: 700;
            background-color: #eef5ff;
        }}
        .report-table tr.abnormal-critical td {{
            color: #8a0031;
            font-weight: 700;
            background-color: #ffe6ee;
        }}
        .report-table tr.abnormal-generic td {{
            color: #7a3e00;
            font-weight: 700;
            background-color: #fff6e9;
        }}
        .muted {{
            color: #666;
        }}
        .xml-fallback {{
            background-color: #f8f9fa;
            border: 1px solid #ddd;
            border-radius: 5px;
            padding: 10px;
            white-space: pre-wrap;
            word-break: break-word;
            font-family: Consolas, "Courier New", monospace;
            font-size: 12px;
        }}
        footer {{
            margin-top: 10px;
            text-align: center;
            color: #666;
            font-size: 10px;
            border-top: 1px solid #eee;
            padding-top: 6px;
        }}
    </style>
</head>
<body>
    <div class="container">
        {report_html}
        <footer>
            Сгенерировано автоматически | Режим: {render_status}
        </footer>
    </div>
</body>
</html>"""

        with open(html_full_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        pdf_saved, pdf_message = save_pdf_via_browser(html_full_path, pdf_full_path)
        if not pdf_saved:
            # Фолбэк на xhtml2pdf, если браузерная печать недоступна.
            pdf_saved, pdf_message = save_pdf_from_html(html_content, pdf_full_path)

        print("\n" + "=" * 60)
        print("✅ УСПЕШНО СОХРАНЕНО!")
        print("=" * 60)
        print(f"📁 HTML файл: {html_full_path}")
        if pdf_saved:
            print(f"📁 PDF файл:  {pdf_full_path}")
            print(f"🔤 PDF шрифт:  {pdf_font_message}")
        else:
            print(f"⚠️ PDF файл не создан: {pdf_message}")
        print(f"🔤 Использована кодировка: {encoding}")
        print("=" * 60)

        return html_full_path

    except ValueError as e:
        print(f"\n❌ Ошибка строгой валидации Base64!")
        print(f"   Подробности: {e}")
        return None
    except base64.binascii.Error as e:
        print(f"\n❌ Ошибка: Некорректный Base64 формат!")
        print(f"   Подробности: {e}")
        return None
    except Exception as e:
        print(f"\n❌ Неожиданная ошибка: {e}")
        import traceback
        traceback.print_exc()
        return None


# Основная программа
if __name__ == "__main__":
    # Устанавливаем chardet если его нет
    try:
        import chardet
    except ImportError:
        print("📦 Установка необходимой библиотеки chardet...")
        os.system(f'"{sys.executable}" -m pip install chardet')
        import chardet

    while True:
        print("\n" + "=" * 60)
        print("ГЛАВНОЕ МЕНЮ")
        print("=" * 60)
        print("1. Декодировать Base64 → XML → HTML + PDF (с автоопределением кодировки)")
        print("2. Выйти")
        print("=" * 60)

        choice = input("\nВаш выбор (1/2): ").strip()

        if choice == '1':
            decode_base64_to_html()
        elif choice == '2':
            print("\n👋 До свидания!")
            break
        else:
            print("❌ Неверный выбор. Попробуйте снова.")