import pytest

from analysis.library import ReportLibrary, UnreadableReport, format_context
from conftest import PAGES_2014, REPORT_2014, REPORT_2020, KeywordEmbeddings, make_pdf


def test_reports_are_listed_in_upload_order(library):
    reports = library.reports()

    assert [r["file"] for r in reports] == [REPORT_2014, REPORT_2020]
    assert reports[0]["pages"] == 3
    assert reports[0]["chunks"] >= 3
    assert reports[0]["opening_text"].startswith("National Diabetes Statistics Report, 2014")


def test_search_finds_the_matching_page_and_labels_it(library):
    chunks = library.search("risk factors smoking obesity physical inactivity", k=1)

    assert chunks[0].metadata == {"source": REPORT_2020, "page": 3}
    assert "Smoking" in chunks[0].page_content


def test_search_can_be_limited_to_one_report(library):
    chunks = library.search("diabetes by age group 45-64 years", k=3, report=REPORT_2014)

    assert chunks
    assert {chunk.metadata["source"] for chunk in chunks} == {REPORT_2014}
    assert any("16.2%" in chunk.page_content for chunk in chunks)


def test_index_is_saved_and_loaded_again(library, settings):
    reopened = ReportLibrary(settings, KeywordEmbeddings())

    assert reopened.report_names() == [REPORT_2014, REPORT_2020]
    assert reopened.search("kidney disease blindness", k=1)[0].metadata["source"] == REPORT_2014


def test_uploading_the_same_name_replaces_the_report(library):
    library.add_report(REPORT_2014, make_pdf(["A replaced report about gestational diabetes only."]))

    assert library.report_names() == [REPORT_2014, REPORT_2020]
    assert library.reports()[0]["pages"] == 1
    texts = [c.page_content for c in library.search("kidney disease blindness", k=10)]
    assert not any("kidney" in text for text in texts)
    assert any("gestational" in text for text in texts)


def test_pdf_without_text_is_refused_and_leaves_nothing_behind(settings):
    library = ReportLibrary(settings, KeywordEmbeddings())

    with pytest.raises(UnreadableReport):
        library.add_report("scan.pdf", make_pdf([""]))

    assert library.reports() == []
    assert not (settings.uploads_dir / "scan.pdf").exists()


def test_file_that_is_not_a_pdf_is_refused(library, settings):
    with pytest.raises(UnreadableReport):
        library.add_report("notes.pdf", b"these bytes are not a PDF")

    assert library.report_names() == [REPORT_2014, REPORT_2020]
    assert not (settings.uploads_dir / "notes.pdf").exists()


def test_failed_embedding_leaves_the_library_unchanged(settings):
    class Flaky(KeywordEmbeddings):
        down = False

        def embed_documents(self, texts):
            if self.down:
                raise RuntimeError("embedding service is down")
            return super().embed_documents(texts)

    embeddings = Flaky()
    library = ReportLibrary(settings, embeddings)
    library.add_report(REPORT_2014, make_pdf(PAGES_2014))
    new_pdf = make_pdf(["A report about gestational diabetes."])

    embeddings.down = True
    with pytest.raises(RuntimeError):
        library.add_report("Report 2021.pdf", new_pdf)
    with pytest.raises(RuntimeError):
        library.add_report(REPORT_2014, new_pdf)

    assert library.report_names() == [REPORT_2014]
    assert not (settings.uploads_dir / "Report 2021.pdf").exists()
    assert (settings.uploads_dir / REPORT_2014).read_bytes() == make_pdf(PAGES_2014)
    indexed = library.search("gestational diabetes", k=10)
    assert len(indexed) == library.reports()[0]["chunks"]
    assert not any("gestational" in chunk.page_content for chunk in indexed)

    embeddings.down = False
    library.add_report("Report 2021.pdf", new_pdf)
    assert library.report_names() == [REPORT_2014, "Report 2021.pdf"]
    assert library.search("gestational", k=1)[0].metadata["source"] == "Report 2021.pdf"
    assert library.search("kidney disease blindness", k=1)[0].metadata["source"] == REPORT_2014


def test_clear_removes_reports_and_index(library, settings):
    library.clear()

    assert library.reports() == []
    assert library.search("diabetes") == []
    assert list(settings.uploads_dir.iterdir()) == []


def test_listing_needs_no_embedding_model(library, settings):
    def fail():
        raise AssertionError("the embedding model must not be created for listing")

    assert ReportLibrary(settings, embeddings_factory=fail).report_names() == [REPORT_2014, REPORT_2020]


def test_format_context_names_file_and_page(library):
    text = format_context(library.search("coexisting conditions complications", k=1))

    assert text.startswith(f"[{REPORT_2014}, page 3]")
    assert PAGES_2014[2].split("\n")[1] in text
