#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Gamal Ayman (جمال أيمن)
"""tahdir.py — تحضير درس من المصادر الأولية، بأمر واحد.

    python3 tahdir.py "الهمزة المتوسطة" --topic-en "hamza orthography" --grade "الثالث الابتدائي"
    python3 tahdir.py "أركان الإسلام" --subject "التربية الدينية" --books 2

الطبقات:
  1. دراسات عربية: بحث في النص الكامل بالعربي (OpenAlex) + ملخص + المجلة والمؤلف (Crossref)
  2. مجلات مفتوحة الوصول (DOAJ)
  3. دراسات إنجليزية عن تدريس الموضوع (OpenAlex)
  4. مصادر أولية: كتب عربية مطبوعة — بندوّر جوّاها على الموضوع، بنجيب رقم الصفحة،
     وبنعمل OCR للصفحة نفسها بنفسنا (OCR الأرشيف ضعيف في العربي)
  5. تحليل صرفي للمفردات (CAMeL Tools): جذر، نوع، تشكيل

كل مصدر جنبه رخصته. مفيش حاجة بتتنشر من هنا، ومفيش حاجة بتتكتب للطالب على طول.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "tahdir/0.1"
TESSDATA = os.environ.get("TESSDATA_PREFIX", "")
MAILTO = os.environ.get("RESEARCH_MAILTO", "")


def get(url, timeout=25, tries=3):
    """إعادة محاولة: الخدمات المجانية بترفض بـ429 لو طلبت بسرعة."""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < tries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < tries - 1:
                time.sleep(2)
                continue
            raise


def openalex(params):
    if MAILTO:
        params["mailto"] = MAILTO
    return get("https://api.openalex.org/works?" + urllib.parse.urlencode(params))


def abstract(work, limit=320):
    inv = work.get("abstract_inverted_index")
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    text = " ".join(pos[i] for i in sorted(pos))
    return (text[:limit] + "…") if len(text) > limit else text


def crossref(doi):
    """المجلة والمؤلف الأول — لتكملة الاستشهاد."""
    if not doi:
        return ""
    try:
        d = get("https://api.crossref.org/works/" + urllib.parse.quote(doi.replace("https://doi.org/", "")), timeout=20, tries=2)
        m = d["message"]
        journal = (m.get("container-title") or [""])[0]
        authors = m.get("author") or []
        first = authors[0].get("family", "") if authors else ""
        bits = [b for b in (journal, first) if b]
        return " · ".join(bits)
    except Exception:
        return ""


def arabic_studies(topic, limit=6):
    try:
        d = openalex({"filter": f"fulltext.search:{topic}", "per-page": str(limit),
                      "select": "title,publication_year,doi,language,cited_by_count,abstract_inverted_index"})
        return d["results"]
    except Exception as e:
        print(f"  ! openalex ar: {e}", file=sys.stderr)
        return []


def english_studies(topic_en, limit=5):
    if not topic_en:
        return []
    try:
        d = openalex({"search": topic_en, "per-page": str(limit),
                      "select": "title,publication_year,doi,cited_by_count,abstract_inverted_index"})
        return d["results"]
    except Exception as e:
        print(f"  ! openalex en: {e}", file=sys.stderr)
        return []


def doaj(topic, limit=5):
    def fetch(q):
        url = ("https://doaj.org/api/search/articles/"
               + urllib.parse.quote(q) + f"?pageSize={limit}")
        out = []
        for r in get(url).get("results", []):
            b = r.get("bibjson", {})
            out.append((b.get("title", ""), b.get("year"),
                        (b.get("journal") or {}).get("title", "")))
        return out

    try:
        rows = fetch(f'bibjson.title:"{topic}"')
        if len(rows) < 3:
            seen = {r[0] for r in rows}
            rows += [r for r in fetch(topic) if r[0] not in seen]
        return rows[:limit]
    except Exception as e:
        print(f"  ! doaj: {e}", file=sys.stderr)
        return []


def archive_books(topic, limit=6):
    try:
        params = {"q": f'"{topic}" AND mediatype:texts',
                  "fl[]": ["identifier", "title", "year", "language", "licenseurl"],
                  "rows": str(limit), "output": "json"}
        d = get("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params, doseq=True))
        return d["response"]["docs"]
    except Exception as e:
        print(f"  ! archive: {e}", file=sys.stderr)
        return []


def inside_pages(identifier, topic):
    """أرقام الصفحات اللي فيها الموضوع جوّا الكتاب — بحث الأرشيف الداخلي.

    فهرس الأرشيف مبني على OCR بتاعه، وOCR العربي عنده ضعيف، فبنجرّب العبارة
    كاملة، وبعدين أطول كلمة فيها.
    """
    variants = [topic] + sorted([w for w in re.split(r"\s+", topic) if len(w) > 3],
                                key=len, reverse=True)[:1]
    for q_text in variants:
        pages = _inside(identifier, q_text)
        if pages:
            return pages, q_text
    return [], None


def _inside(identifier, q_text):
    try:
        meta = get(f"https://archive.org/metadata/{identifier}")
        server, path = meta.get("server"), meta.get("dir")
        if not server or not path:
            return []
        q = urllib.parse.quote(q_text)
        d = get(f"https://{server}/fulltext/inside.php?item_id={identifier}&doc={identifier}&path={path}&q={q}", tries=2)
        counts = {}
        for m in d.get("matches", []):
            for par in m.get("par", []):
                p = par.get("page")
                if isinstance(p, int):
                    counts[p] = counts.get(p, 0) + 1
        return [p for p, _ in sorted(counts.items(), key=lambda kv: -kv[1])]
    except Exception:
        return []


def ocr_ready(lang="ara"):
    """True if tesseract and the language data are installed."""
    try:
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=15,
                           env=dict(os.environ, **({"TESSDATA_PREFIX": TESSDATA} if TESSDATA else {})))
        return lang in r.stdout.split()
    except Exception:
        return False


def ocr_page(identifier, page, lang="ara"):
    """OCR بنفسنا: OCR الأرشيف في العربي ضعيف جداً (قاسناه: ٢٪ كلمات صحيحة)."""
    img = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False).name
    try:
        url = f"https://archive.org/download/{identifier}/page/n{page}_w1600.jpg"
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=45) as r:
            open(img, "wb").write(r.read())
        out = img[:-4]
        env = dict(os.environ)
        if TESSDATA:
            env["TESSDATA_PREFIX"] = TESSDATA
        subprocess.run(["tesseract", img, out, "-l", lang, "--psm", "6"],
                       check=True, env=env, capture_output=True)
        with open(out + ".txt", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        print(f"  ! ocr {identifier} p{page}: {e}", file=sys.stderr)
        return ""
    finally:
        for p in (img, img[:-4] + ".txt"):
            try:
                os.unlink(p)
            except OSError:
                pass


def snippet(text, width=300):
    """أول كلام مفيد من الصفحة، من غير سطر الترويسة."""
    lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 25]
    if not lines:
        return ""
    body = " ".join(lines[1:3] if len(lines) > 2 else lines)
    words = body.split()
    # شيل شظايا الحروف اللي OCR بيسيبها في أول السطر
    while words and len(words[0]) <= 2:
        words.pop(0)
    body = " ".join(words)
    return (body[:width] + "…") if len(body) > width else body


def morphology(words):
    try:
        from camel_tools.morphology.database import MorphologyDB
        from camel_tools.morphology.analyzer import Analyzer
        an = Analyzer(MorphologyDB.builtin_db("calima-msa-r13"))
    except Exception:
        return []
    out = []
    for w in words:
        try:
            res = an.analyze(w)
            if not res:
                out.append((w, "", "", ""))
                continue
            b = res[0]
            out.append((w, (b.get("root") or "").replace("#", "و/ي"), b.get("pos", ""), b.get("diac", "")))
        except Exception:
            out.append((w, "", "", ""))
    return out


def licence_line(book):
    lic = book.get("licenseurl")
    year = str(book.get("year") or "")
    if lic:
        return f"الرخصة المعلنة: {lic}"
    if year.isdigit() and int(year) >= 1950:
        return ("⚠ كتاب حديث مرفوع من غير رخصة معلنة — **مش ملكية عامة**. "
                "اقرا منه للتحضير الشخصي، ومتنقلش منه نص لمادة بتتوزع.")
    return "الرخصة غير معلنة. المطبوع قبل ١٩٢٩ ملكية عامة في الغالب — راجع صفحة الكتاب."


def build(topic, topic_en, grade, subject, books_wanted, out_path):
    print(f"→ {topic}")
    ar = arabic_studies(topic)
    dj = doaj(topic)
    en = english_studies(topic_en)
    bk = archive_books(topic)

    L = [f"# تحضير درس: {topic}\n"]
    meta = [x for x in (grade, subject) if x]
    if meta:
        L.append("**" + " · ".join(meta) + "**\n")
    L.append("\nمصادر للتحضير، مش نص جاهز للطالب. كل مصدر جنبه رخصته.\n")

    # ---- خلاصة
    L.append("\n## خلاصة\n")
    def n(count, one, few, many):
        return one if count == 1 else (few if 2 <= count <= 10 else many)
    L.append(f"- {len(ar)} {n(len(ar), 'دراسة عربية', 'دراسات عربية', 'دراسة عربية')}، "
             f"و{len(dj)} من مجلات مفتوحة، "
             f"و{len(en)} {n(len(en), 'دراسة إنجليزية', 'دراسات إنجليزية', 'دراسة إنجليزية')}، "
             f"و{len(bk)} {n(len(bk), 'كتاب مطبوع', 'كتب مطبوعة', 'كتاب مطبوع')}.\n")
    if ar:
        top = ar[0]
        L.append(f"- أقرب دراسة للموضوع: «{top.get('title')}» ({top.get('publication_year') or 'بدون سنة'})"
                 + (f" — https://doi.org/{top['doi'].split('doi.org/')[-1]}" if top.get("doi") else "") + "\n")
    L.append("- الصفحات في الكتب اتحددت بالبحث جوّا الكتاب، والنص اللي تحت منها بـ OCR من عندنا — مش منقول حرفياً.\n")

    # ---- دراسات عربية
    L.append("\n## دراسات عربية\n")
    if ar:
        for i, w in enumerate(ar, 1):
            doi = (w.get("doi") or "").replace("https://doi.org/", "")
            extra = crossref(doi) if doi else ""
            L.append(f"{i}. **{w.get('title')}** — {w.get('publication_year') or 'بدون سنة'}\n")
            if extra:
                L.append(f"   {extra}\n")
            if doi:
                L.append(f"   https://doi.org/{doi}\n")
            ab = abstract(w)
            if ab:
                L.append(f"   > {ab}\n")
    else:
        L.append("_مفيش نتايج. جرّب صيغة أضيق للموضوع._\n")

    if dj:
        L.append("\n### من مجلات مفتوحة الوصول (DOAJ)\n")
        for t, y, j in dj:
            L.append(f"- {t} — {y or ''} · {j}\n")

    if en:
        L.append("\n## دراسات إنجليزية\n")
        for i, w in enumerate(en, 1):
            doi = (w.get("doi") or "").replace("https://doi.org/", "")
            L.append(f"{i}. **{w.get('title')}** — {w.get('publication_year') or ''}"
                     + (f" · https://doi.org/{doi}" if doi else "") + "\n")
            ab = abstract(w, 240)
            if ab:
                L.append(f"   > {ab}\n")

    # ---- مصادر أولية
    L.append("\n## من الكتب المطبوعة\n")
    used = 0
    can_ocr = ocr_ready()
    if not can_ocr:
        L.append("_OCR غير متاح: ثبّت tesseract وبيانات اللغة العربية (ara). هنكتفي برقم الصفحة._\n\n")
    for book in bk:
        if used >= books_wanted:
            break
        ident = book.get("identifier")
        pages, used_query = inside_pages(ident, topic)
        L.append(f"### {book.get('title')} {('(' + str(book.get('year')) + ')') if book.get('year') else ''}\n")
        L.append(f"- أرشيف: https://archive.org/details/{ident}\n")
        L.append(f"- {licence_line(book)}\n")
        if pages:
            page = pages[0]
            if used_query != topic:
                L.append(f"- بحثنا بجوه بـ «{used_query}» (العبارة كاملة ما رجّعتش نتايج).\n")
            L.append(f"- الصفحة اللي فيها الموضوع: https://archive.org/details/{ident}/page/n{page}/mode/2up"
                     + (f"  (وفي {len(pages)} صفحة تانية)" if len(pages) > 1 else "") + "\n")
            text = ocr_page(ident, page) if can_ocr else ""
            snip = snippet(text)
            if snip:
                L.append(f"- مقتطف من OCR (راجعه قبل النقل — دقة المطبوع القديم ضعيفة):\n\n  > {snip}\n")
                used += 1
        else:
            L.append("- ⚠ بحث الأرشيف جوّا الكتاب ما رجّعش نتايج. فهرسه النصي مبني على OCR بتاعه، "
                     "والعربي عنده ضعيف — يعني الكتاب غالباً مش مفهرس، مش إن الموضوع مش موجود. "
                     "الصفحة تتحدد يدوياً من الصور.\n")
        L.append("\n")

    # ---- صرف
    words = [w for w in re.split(r"[\s،,]+", topic) if len(w) > 1]
    morph = morphology(words)
    if morph:
        L.append("## تحليل صرفي للمفردات\n")
        L.append("| الكلمة | الجذر | النوع | مشكولة |\n|---|---|---|---|\n")
        for w, root, pos, diac in morph:
            L.append(f"| {w} | {root or '—'} | {pos or '—'} | {diac or '—'} |\n")
        L.append("\nCAMeL Tools (كود MIT، قاعدة MSA برخصة GPL-2.0). «و/ي» في الجذر = حرف علة محذوف "
                 "(وسَط ← المتوسِّطة). التشكيل آلي — راجعه قبل الطباعة.\n")

    # ---- رخص
    L.append("\n## الرخص والحدود\n")
    L.append("- OpenAlex: البيانات CC0، والملخصات ملك الناشرين — اقتبس بالـ DOI.\n")
    L.append("- DOAJ: مجلات مفتوحة، وراجع رخصة كل مقال على صفحته.\n")
    L.append("- كتب الأرشيف: راجع الرخصة المذكورة فوق كل كتاب قبل أي استخدام في مادة تتوزع.\n")
    L.append("- OpenITI (لو استخدمتها): CC BY-NC-SA 4.0 — نسب المصدر، وممنوع استخدام تجاري للمادة نفسها.\n")
    L.append("- المقتطفات من OCR مش منقولة حرفياً، ونسبة خطأ المطبوع القديم عالية. الاقتباس في الحصة يحتاج مراجعة بشرية.\n")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("".join(L))
    print(f"✓ {out_path}  (عربي {len(ar)}، DOAJ {len(dj)}، إنجليزي {len(en)}، كتب {len(bk)}، صفحات OCR {used})")


def main():
    p = argparse.ArgumentParser(description="تحضير درس من المصادر الأولية")
    p.add_argument("topic")
    p.add_argument("--topic-en", default="")
    p.add_argument("--grade", default="")
    p.add_argument("--subject", default="")
    p.add_argument("--books", type=int, default=2, help="عدد الكتب اللي نعمل لها OCR")
    p.add_argument("--out", default="prep.md")
    a = p.parse_args()
    build(a.topic, a.topic_en, a.grade, a.subject, a.books, a.out)


if __name__ == "__main__":
    main()
