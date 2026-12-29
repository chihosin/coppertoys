"""Language selection for generated captions. Preserve user and CAD text verbatim."""

import re

_KEYS = (
    "sheet",
    "file",
    "document",
    "drawnBy",
    "date",
    "checkedBy",
    "approvedBy",
    "caution",
)
_CAPTIONS = {
    "en": (
        "SHEET",
        "FILE",
        "DOC",
        "DRAWN BY",
        "DATE",
        "CHECKED BY",
        "APPROVED BY",
        "CAUTION",
    ),
    "zh": ("图页", "文件", "图号", "绘图", "日期", "审核", "批准", "注意"),
    "zh-hant": ("圖頁", "檔案", "圖號", "繪圖", "日期", "審核", "核准", "注意"),
    "ja": ("シート", "ファイル", "図番", "製図", "日付", "確認", "承認", "注意"),
    "ko": ("시트", "파일", "도면 번호", "작성", "날짜", "검토", "승인", "주의"),
    "fr": (
        "FEUILLE",
        "FICHIER",
        "N° PLAN",
        "DESSIN",
        "DATE",
        "VÉRIFICATION",
        "APPROBATION",
        "ATTENTION",
    ),
    "de": (
        "BLATT",
        "DATEI",
        "ZEICHNUNGSNR.",
        "GEZEICHNET",
        "DATUM",
        "GEPRÜFT",
        "FREIGEGEBEN",
        "ACHTUNG",
    ),
    "es": (
        "HOJA",
        "ARCHIVO",
        "N.º PLANO",
        "DIBUJÓ",
        "FECHA",
        "REVISÓ",
        "APROBÓ",
        "PRECAUCIÓN",
    ),
    "pt": (
        "FOLHA",
        "ARQUIVO",
        "Nº DESENHO",
        "DESENHO",
        "DATA",
        "REVISÃO",
        "APROVAÇÃO",
        "ATENÇÃO",
    ),
    "it": (
        "FOGLIO",
        "FILE",
        "N. DISEGNO",
        "DISEGNATO",
        "DATA",
        "VERIFICATO",
        "APPROVATO",
        "ATTENZIONE",
    ),
}


def language_tag(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})*", value
    ):
        raise ValueError("Expected a language tag such as en or zh-Hans")
    return value.replace("_", "-").lower()


def captions(language, translations):
    tag = language_tag(language)
    base, *parts = tag.split("-")
    key = base
    if base == "zh" and (
        "hant" in parts
        or ("hans" not in parts and {"hk", "tw", "mo"}.intersection(parts))
    ):
        key = "zh-hant"
    labels = dict(zip(_KEYS, _CAPTIONS.get(key, _CAPTIONS["en"]), strict=True))
    if not isinstance(translations, dict):
        raise TypeError("Expected translations by language")
    overrides = {}
    for name, fields in translations.items():
        locale = language_tag(name)
        if (
            locale in overrides
            or not isinstance(fields, dict)
            or fields.keys() - labels.keys()
            or any(
                not isinstance(v, str) or not v.strip() or not v.isprintable()
                for v in fields.values()
            )
        ):
            raise ValueError(f"Invalid schematic translations for {name}")
        overrides[locale] = fields
    return labels | overrides.get(base, {}) | overrides.get(tag, {})


def is_caution(text, prefix):
    marker = prefix if isinstance(prefix, str) and prefix else "CAUTION"
    return str(text).casefold().startswith(("caution", marker.casefold()))


def page_number(language, index, count):
    separator = "OF" if language_tag(language).split("-")[0] == "en" else "/"
    return f"{index:02}  {separator}  {count:02}"
