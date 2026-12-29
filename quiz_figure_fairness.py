#!/usr/bin/env python3
"""Read-only image checks for a narrow subset of Canvas Classic QTI exports."""
import argparse
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
import zipfile

MAX_ENTRIES = 5000
MAX_ZIP = 128 * 1024 * 1024
MAX_XML = 4 * 1024 * 1024
MAX_TOTAL_XML = 24 * 1024 * 1024
MAX_ITEMS = 10000
BANNED_XML = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class Finding:
    code: str
    file: str
    item_id: str
    figure: int
    field: str
    detail: str


def name(element):
    return element.tag.rsplit("}", 1)[-1]


def children(element, *names):
    return [child for child in element if name(child) in names]


def one(element, child_name):
    matches = children(element, child_name)
    return matches[0] if len(matches) == 1 else None


def norm(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize(
        "NFKC", value).casefold(), re.UNICODE))


class PromptHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []
        self.text = []
        self.frames = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style"}:
            self.ignored += 1
        if self.ignored:
            return
        if tag == "figure":
            self.frames.append(dict(ids=[], caption=[], in_caption=False))
        elif tag == "figcaption" and self.frames:
            self.frames[-1]["in_caption"] = True
        elif tag == "img":
            if self.frames:
                self.frames[-1]["ids"].append(len(self.images))
            self.images.append({
                "src": attrs.get("src") or "",
                "alt": attrs.get("alt"),
                "decorative": (attrs.get("role") or "").lower() in {"none", "presentation"}
                              or (attrs.get("aria-hidden") or "").lower() == "true",
                "fields": {k: attrs.get(k) or "" for k in ("alt", "title", "aria-label")},
            })

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.ignored = max(0, self.ignored - 1)
        if self.ignored:
            return
        if tag == "figcaption" and self.frames:
            self.frames[-1]["in_caption"] = False
        elif tag == "figure" and self.frames:
            frame = self.frames.pop()
            for i in frame["ids"]:
                self.images[i]["fields"]["caption"] = " ".join(frame["caption"])

    def handle_data(self, data):
        if not self.ignored:
            self.text.append(data)
            if self.frames and self.frames[-1]["in_caption"]:
                self.frames[-1]["caption"].append(data.strip())


def html(value):
    parsed = PromptHTML()
    parsed.feed(value)
    parsed.close()
    return parsed


def material_images(mat):
    for node in mat:
        if name(node) == "mattext":
            yield from html("".join(node.itertext())).images
        elif name(node) == "matimage":
            yield {"src": node.get("uri", ""), "alt": node.get("alt"),
                   "decorative": False, "fields": {"alt": node.get("alt", "")}}


def correct_answer(item, presentation):
    # Classic multiple-choice only. Unsupported or ambiguous scoring never
    # produces a guessed answer. Positive scoring must be direct and unique.
    responses = children(presentation, "response_lid")
    processing = one(item, "resprocessing")
    if len(responses) != 1 or processing is None:
        return None
    response = responses[0]
    if response.get("rcardinality", "Single").lower() != "single":
        return None
    renderer = one(response, "render_choice")
    if renderer is None or not response.get("ident"):
        return None
    labels = children(renderer, "response_label")
    if len(labels) < 2 or len({x.get("ident") for x in labels}) != len(labels):
        return None
    positive = []
    for rule in children(processing, "respcondition"):
        scores = children(rule, "setvar")
        if any((s.get("varname", "SCORE").upper() != "SCORE" or
                s.get("action", "Set").lower() != "set" or
                not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", (s.text or "").strip()))
               for s in scores):
            return None
        if not any(float(s.text) > 0 for s in scores):
            continue
        cond = one(rule, "conditionvar")
        if (cond is None or len(cond) != 1 or name(cond[0]) != "varequal" or
                cond[0].get("respident") != response.get("ident")):
            return None
        positive.append((cond[0].text or "").strip())
    if len(positive) != 1 or not positive[0]:
        return None
    for choice in labels:
        if choice.get("ident") != positive[0]:
            continue
        mats = children(choice, "material")
        ts = [t for m in mats for t in children(m, "mattext")]
        value = norm(" ".join(" ".join(html("".join(t.itertext())).text) for t in ts))
        if len(value) >= 4 and not value.isdecimal() and value not in {"true", "false", "none"}:
            return value
    return None


def filename(src):
    try:
        p = urlsplit(src)
    except ValueError:
        return ""
    if p.scheme and p.scheme not in {"https", "http", "file"}:
        return ""
    leaf = unquote(p.path).rstrip("/").rsplit("/", 1)[-1]
    return leaf.rsplit(".", 1)[0] if "." in leaf else leaf


def audit_package(path):
    result = {"items": 0, "figures": 0, "answer_checked_items": 0, "findings": []}
    if path.stat().st_size > MAX_ZIP:
        raise InputError("ZIP is larger than 128 MiB")
    total = 0
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_ENTRIES:
            raise InputError("ZIP has more than 5,000 entries")
        for info in infos:
            if info.is_dir() or not info.filename.lower().endswith(".xml"):
                continue
            if info.file_size > MAX_XML or (total := total + info.file_size) > MAX_TOTAL_XML:
                raise InputError("ZIP exceeds XML size limits")
            with archive.open(info) as stream:
                raw = stream.read(MAX_XML + 1)
            if len(raw) > MAX_XML:
                raise InputError("XML entry exceeds size limit")
            try:
                source = raw.decode("utf-8-sig")
                if BANNED_XML.search(source):
                    raise InputError(f"{info.filename}: DTD and entity declarations are not accepted")
                root = ET.fromstring(source)
            except (UnicodeError, ET.ParseError) as err:
                raise InputError(f"{info.filename}: expected well-formed UTF-8 XML") from err
            if name(root) != "questestinterop":
                continue
            for item in (node for node in root.iter() if name(node) == "item"):
                result["items"] += 1
                if result["items"] > MAX_ITEMS:
                    raise InputError("ZIP has more than 10,000 question items")
                p = one(item, "presentation")
                if p is None:
                    continue
                media = [img for mat in children(p, "material") for img in material_images(mat)]
                if not media:
                    continue
                key = correct_answer(item, p)
                result["answer_checked_items"] += key is not None
                itemid = item.get("ident") or f"(item {result['items']})"
                for figure, img in enumerate(media, 1):
                    result["figures"] += 1

                    def report(code, field, detail):
                        result["findings"].append(asdict(Finding(
                            code, info.filename, itemid, figure, field, detail)))

                    alt = img["alt"]
                    if (alt is None or not alt.strip()) and not img["decorative"]:
                        report("review-alt", "alt", "No nonblank alt text; confirm the figure has an equivalent and is not decorative.")
                    if key:
                        for field, val in {**img["fields"], "filename": filename(img["src"])}.items():
                            if f" {key} " in f" {norm(val)} ":
                                report("review-answer-phrase", field,
                                       "Exact correct-answer phrase occurs here; confirm it does not reveal what students must infer.")
    if result["items"] == 0:
        raise InputError("No QTI 1.x question items found; only Canvas Classic-style QTI is supported")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="local Canvas Classic QTI export ZIP")
    parser.add_argument("--json", action="store_true", help="print JSON rather than text")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any review findings were reported")
    args = parser.parse_args(argv)
    try:
        report = audit_package(args.package)
    except (OSError, InputError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as err:
        print(f"Cannot read quiz package: {err}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['items']} question(s), {report['figures']} prompt figure(s), "
              f"{report['answer_checked_items']} figure-item(s) with a recognized answer key.")
        for f in report["findings"]:
            print(f"{ascii(f['file'])}:{ascii(f['item_id'])}: figure {f['figure']} "
                  f"{f['field']} [{f['code']}] {f['detail']}")
        print(f"{len(report['findings'])} review finding(s). Not an accessibility certification.")
    return int(args.strict and bool(report["findings"]))


if __name__ == "__main__":
    sys.exit(main())
