# تحضير (Tahdir)

One command that builds a lesson-preparation brief for an Arabic teacher from open sources. You give it a topic, it writes a Markdown file with studies, journals, books and licence notes.

**Version 0.1.0.** Written by Gamal Ayman with AI assistance. Tested with the automated tests in the repository. No independent human review yet.

## ماذا يفعل؟ (Arabic summary)

أمر واحد بياخد موضوع الدرس ويطلّع ملف تحضير فيه: دراسات عربية بملخصاتها واستشهاد كامل، مجلات مفتوحة الوصول، دراسات إنجليزية، وكتب مطبوعة من أرشيف الإنترنت مع رقم الصفحة اللي فيها الموضوع ومقتطف OCR قصير، وجنب كل مصدر رخصته. ده تحضير للمعلّم، مش نص جاهز للطالب.

## Use

```
python3 tahdir.py "الهمزة المتوسطة" --topic-en "hamza orthography" --grade "الثالث الابتدائي" --subject "اللغة العربية"
python3 tahdir.py "أركان الإسلام" --subject "التربية الدينية" --books 2 --out prep.md
```

Python 3 and the standard library are enough (tested on Python 3.10). The brief is written in Egyptian Arabic.

Optional, for more layers:

- `tesseract` with the Arabic data (`ara`) turns on the book-page excerpt. Without it the brief still gives the page number and says OCR is off. Set `TESSDATA_PREFIX` if the data is in a custom folder.
- `camel_tools` with its MSA database adds a root and diacritics table for the words of the topic.
- `RESEARCH_MAILTO` (your email) is sent to OpenAlex, which gives polite-pool rate limits.

## What it queries

| Layer | Source | What it returns |
|---|---|---|
| Arabic studies | OpenAlex full-text search | title, year, DOI, abstract |
| Citation | Crossref | journal and first author per DOI |
| Open journals | DOAJ | article title, year, journal |
| English studies | OpenAlex | title, year, DOI, abstract |
| Books | Internet Archive search and in-book search | title, year, page number, declared licence |

Nothing is stored and nothing is uploaded. The tool makes read-only requests and writes one local Markdown file. It does not bundle any book, article or abstract. The page image used for OCR is downloaded to a temporary file, read, and deleted.

## Licences of what it shows

- OpenAlex metadata is CC0. Abstracts belong to their publishers: quote them with the DOI.
- Each Internet Archive book shows its declared licence. A book from 1950 or later with no declared licence is flagged as **not public domain**. Use it for your own preparation only.
- Short OCR excerpts are for checking the page. They are not verbatim and the error rate on old print is high.
- CAMeL Tools code is MIT. Its MSA database is GPL-2.0. It is optional and not bundled.

## Limits

1. The Internet Archive's in-book search is built on its own OCR, which is weak for Arabic. Many Arabic books return no page. The brief says so instead of guessing.
2. Search quality depends on how the topic is phrased. A narrower phrase often helps.
3. Results come from live services, so two runs can differ. Free services sometimes answer 429. The tool retries a few times, then skips that layer.
4. It finds sources. It does not judge them. A human has to read before anything goes in front of pupils.
5. Tested with mocked network calls and live runs on Python 3.10 on Linux. The OCR excerpt path was not exercised in the final review run because the Arabic OCR data was not installed there, and the morphology table was not exercised because CAMeL Tools was not installed. Not tested on Windows.

## Tests

```
python3 -m unittest discover -s tests
```
