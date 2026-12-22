
import ntpath
import re


# FTK may append an eight-character hexadecimal identifier to filenames.
FTK_HASH_SUFFIX_PATTERN = re.compile(r"_[0-9a-fA-F]{8}$")


def _strip_ftk_hash_suffix(filename: str) -> str:
    """Remove only an exact trailing FTK-style hash suffix."""
    return FTK_HASH_SUFFIX_PATTERN.sub("", filename)


# Compound extensions must be checked before ordinary extensions.
COMPOUND_EXTENSIONS = {
    ".tar.gz": "archive",
    ".tar.bz2": "archive",
    ".tar.xz": "archive",
    ".tar.zst": "archive",
    ".tar.lz": "archive",
    ".sql.gz": "database",
    ".nii.gz": "forensic",
    ".ome.tif": "image",
    ".ome.tiff": "image",
}


# Extensible catalogue of recognised file extensions.
# Unknown extensions are retained rather than discarded.
EXTENSION_CATEGORIES = {
    "executable": {
        "exe", "dll", "sys", "drv", "ocx", "scr", "com", "cpl",
        "msi", "msp", "mst", "app", "deb", "rpm", "bin", "elf",
        "so", "dylib", "ko", "apk", "ipa", "appx", "msix",
        "jar", "class", "wasm", "tlb", "ax",
        "pyd", "acm", "tsp", "ime", "rll", "efi",
    },
    "script": {
        "ps1", "psm1", "psd1", "bat", "cmd", "vbs", "vbe",
        "js", "jse", "wsf", "wsh", "hta", "sh", "bash",
        "zsh", "fish", "py", "pyw", "pl", "pm", "rb",
        "php", "asp", "aspx", "jsp", "jspx", "lua",
        "tcl", "awk", "sed", "ps1xml",
    },
    "document": {
        "doc", "docx", "docm", "dot", "dotx", "dotm",
        "odt", "ott", "rtf", "txt", "pdf", "xps",
        "pages", "wpd", "wps", "tex", "md", "markdown",
        "chm", "h1s", "mo", "wpl", "lex",
        "jtp", "dic", "h1k", "hlp", "feed-ms",
    },
    "spreadsheet": {
        "xls", "xlsx", "xlsm", "xlsb", "xlt", "xltx",
        "xltm", "ods", "ots", "csv", "tsv", "numbers",
    },
    "presentation": {
        "ppt", "pptx", "pptm", "pps", "ppsx", "ppsm",
        "pot", "potx", "potm", "odp", "key",
    },
    "archive": {
        "zip", "rar", "7z", "tar", "gz", "bz2", "xz",
        "zst", "lz", "lzma", "cab", "iso", "img",
        "dmg", "pkg", "ar", "cpio", "jar", "war",
        "ear", "apk", "xar", "ace", "arc", "sit",
        "sitx", "tgz", "tbz", "txz", "pak", "xap",
    },
    "image": {
        "jpg", "jpeg", "png", "gif", "bmp", "tif",
        "tiff", "webp", "heic", "heif", "raw", "cr2",
        "nef", "arw", "dng", "svg", "ico", "icns",
        "psd", "ai", "eps", "indd", "xcf", "jp2",
        "j2k", "avif", "ome.tif", "ome.tiff",
        "emf", "wmf", "cur", "dxt",
    },
    "audio": {
        "mp3", "wav", "flac", "aac", "ogg", "oga",
        "m4a", "wma", "aiff", "aif", "mid", "midi",
        "opus", "amr", "ape",
    },
    "video": {
        "mp4", "avi", "mkv", "mov", "wmv", "flv",
        "webm", "m4v", "mpeg", "mpg", "3gp", "mts",
        "m2ts", "vob", "ogv", "asf", "rm", "rmvb",
    },
    "database": {
        "db", "sqlite", "sqlite3", "db3", "mdb", "accdb",
        "mdf", "ldf", "ndf", "bak", "ibd", "frm",
        "myd", "myi", "dbf", "pdb", "realm", "leveldb",
        "sst", "ldb", "wal", "journal", "sql", "dump",
        "bson", "rdb",
    },
    "email": {
        "eml", "msg", "pst", "ost", "mbox", "mbx",
        "wab", "olk", "oft", "ics", "vcf",
    },
    "forensic": {
        "e01", "ex01", "s01", "aff", "aff4", "raw",
        "dd", "001", "ad1", "l01", "lx01", "vmdk",
        "vhd", "vhdx", "vdi", "qcow", "qcow2",
        "mem", "dmp", "dump", "crash", "vmem",
        "vmss", "vmssx", "evtx", "evt", "pf",
        "lnk", "automaticdestinations-ms",
        "customdestinations-ms", "reg", "dat",
        "diagpkg", "regtrans-ms", "log1", "log2",
        "jrs", "blf",
    },
    "log": {
        "log", "logs", "etl", "trace", "out",
        "journal", "syslog", "audit",
    },
    "configuration": {
        "ini", "cfg", "conf", "config", "yaml", "yml",
        "toml", "json", "xml", "plist", "properties",
        "env", "inf", "manifest", "reg", "desktop",
        "service", "rules", "policy",

        # Windows system and driver resources
        "mui", "gpd", "man", "cdf-ms", "pnf",
        "ppd", "inf_loc", "mof", "mum", "nls",
        "xrm-ms", "adml", "admx", "icc", "ptxml",
        "mfl", "gdl", "targets", "strings",
        "xsl", "xsd", "tbl", "resx",

        # Additional Windows and application resources
        "rbf", "msc", "icm", "nlp", "vdf",
        "default", "imd", "rsp", "mib",
        "theme", "uninstall", "hxk",
        "dtd", "lng", "eftx", "library-ms",

        # Other application and system configuration
        "browser",
    },
    "source_code": {
        "c", "h", "cpp", "hpp", "cc", "cs", "java",
        "kt", "kts", "swift", "go", "rs", "rb", "py",
        "ipynb", "r", "m", "mm", "sql", "html", "htm",
        "css", "scss", "sass", "less", "ts", "tsx",
        "jsx", "vue", "svelte", "dart", "ex", "exs",
        "erl", "hrl", "hs", "lhs", "scala", "clj",
        "cljs", "fs", "fsx", "vb", "vbs", "pas",
        "pp", "asm", "s", "pl", "pm", "resx", "exp",
        "inc",
    },
    "web": {
        "html", "htm", "xhtml", "css", "js", "mjs",
        "cjs", "ts", "map", "wasm", "manifest",
        "xsl", "xsd", "ascx", "url", "master",
    },
    "certificate": {
        "cer", "crt", "der", "pem", "p7b", "p7c",
        "p7s", "p12", "pfx", "key", "csr", "jks",
        "keystore", "asc", "gpg", "pgp",
    },
    "windows_catalog": {
        "cat",
    },
    "font": {
        "ttf", "otf", "woff", "woff2", "eot", "fon",
        "fnt", "ttc", "compositefont",
    },
    "virtual_disk": {
        "vmdk", "vhd", "vhdx", "vdi", "qcow",
        "qcow2", "vma", "ova", "ovf", "vbox",
        "vbox-prev", "vbox-extpack",
    },
}


# Explicit primary categories for ambiguous extensions.
# Other possible categories are returned as alternatives.
EXTENSION_PREFERENCES = {
    "apk": "executable",
    "css": "web",
    "dump": "forensic",
    "htm": "web",
    "html": "web",
    "jar": "executable",
    "journal": "database",
    "js": "script",
    "key": "certificate",
    "manifest": "configuration",
    "pl": "script",
    "pm": "script",
    "py": "script",
    "qcow": "virtual_disk",
    "qcow2": "virtual_disk",
    "rb": "script",
    "raw": "forensic",
    "reg": "forensic",
    "sql": "database",
    "ts": "source_code",
    "vbs": "script",
    "vdi": "virtual_disk",
    "vhd": "virtual_disk",
    "vhdx": "virtual_disk",
    "vmdk": "virtual_disk",
    "wasm": "executable",
    "resx": "configuration",
    "xsl": "configuration",
    "xsd": "configuration",
}


HIGH_PRIORITY = {
    "executable",
    "script",
    "database",
    "email",
    "forensic",
    "virtual_disk",
    "certificate",
    "windows_catalog",
}


MEDIUM_PRIORITY = {
    "archive",
    "configuration",
    "log",
    "document",
    "spreadsheet",
    "presentation",
    "source_code",
    "web",
    "font",
}


def _build_extension_lookup():
    lookup = {}

    for category, extensions in EXTENSION_CATEGORIES.items():
        for extension in extensions:
            lookup.setdefault(extension.lower(), []).append(category)

    primary_lookup = {}
    alternatives_lookup = {}

    for extension, categories in lookup.items():
        preferred = EXTENSION_PREFERENCES.get(extension)

        if preferred and preferred in categories:
            primary = preferred
        else:
            primary = categories[0]

        primary_lookup[extension] = primary

        alternatives_lookup[extension] = [
            category
            for category in categories
            if category != primary
        ]

    return primary_lookup, alternatives_lookup


EXTENSION_LOOKUP, EXTENSION_ALTERNATIVES = _build_extension_lookup()


def extract_extension(file_path: str) -> str | None:
    """
    Extract the final extension from a Windows or Unix-style path.

    A trailing FTK-style _XXXXXXXX suffix is ignored for classification.
    The original path is never modified.

    Hidden files such as .bashrc are treated as extensionless.
    """

    if not file_path:
        return None

    filename = ntpath.basename(str(file_path).replace("/", "\\"))

    if not filename or filename in {".", ".."}:
        return None

    filename = _strip_ftk_hash_suffix(filename)

    if not filename or filename.endswith("."):
        return None

    if filename.startswith(".") and filename.count(".") == 1:
        return None

    if "." not in filename:
        return None

    return filename.rsplit(".", 1)[-1].lower()


def classify_file(file_path: str) -> dict:
    """
    Classify an FTK artifact using its filename extension.

    This is metadata-based triage, not content verification or malware detection.
    The original filename and path are preserved in the returned metadata.
    """

    original_filename = ntpath.basename(
        str(file_path).replace("/", "\\")
    )

    classification_filename = _strip_ftk_hash_suffix(
        original_filename
    )
    lower_filename = classification_filename.lower()

    # Recognise only observed DLL-backed Microsoft Office naming patterns.
    # Other variants, such as REST.IDX_DLL, remain unknown.
    if lower_filename.endswith(".dll.trx_dll"):
        extension = "dll"
    elif lower_filename.endswith(".dll.idx_dll"):
        extension = "dll"
    else:
        extension = extract_extension(file_path)

    if not extension:
        return {
            "filename": original_filename,
            "extension": None,
            "extension_status": "no_extension",
            "category": "extensionless",
            "alternative_categories": [],
            "recommendation": "Review",
            "recommendation_reason": (
                "No file extension was identified. Inspect the file "
                "using FTK Imager and Magika."
            ),
        }

    compound_extension = None

    for candidate in sorted(
        COMPOUND_EXTENSIONS,
        key=len,
        reverse=True,
    ):
        if lower_filename.endswith(candidate):
            compound_extension = candidate
            break

    if compound_extension:
        extension = compound_extension
        category = COMPOUND_EXTENSIONS[compound_extension]
        alternative_categories = []
    else:
        category = EXTENSION_LOOKUP.get(extension)
        alternative_categories = EXTENSION_ALTERNATIVES.get(
            extension,
            [],
        )

    if category is None:
        return {
            "filename": original_filename,
            "extension": extension,
            "extension_status": "unknown",
            "category": "unknown",
            "alternative_categories": [],
            "recommendation": "Review",
            "recommendation_reason": (
                "Extension is not present in the current catalogue. "
                "Retain for manual examination and content identification."
            ),
        }

    if category in HIGH_PRIORITY:
        recommendation = "High"
        reason = (
            f"{category.replace('_', ' ').title()} files may contain "
            "important investigative evidence. Prioritise export and examination."
        )
    elif category in MEDIUM_PRIORITY:
        recommendation = "Medium"
        reason = (
            f"{category.replace('_', ' ').title()} files may provide "
            "useful investigative context. Consider exporting for examination."
        )
    else:
        recommendation = "Standard"
        reason = (
            f"Recognised {category.replace('_', ' ')} file. "
            "Retain in the triage results for investigator review."
        )

    return {
        "filename": original_filename,
        "extension": extension,
        "extension_status": "known",
        "category": category,
        "alternative_categories": alternative_categories,
        "recommendation": recommendation,
        "recommendation_reason": reason,
    }
