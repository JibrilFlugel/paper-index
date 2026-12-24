import json

from kb.report import RunReport, estimate_chunks, write_report


def sample_report():
    return RunReport(
        run_at="2026-12-26T02:00:00Z", mode="live", duration_s=1.5,
        articles_seen=399, pages=4, drafts_skipped=0,
        counts={"added": 1, "updated": 0, "skipped": 398, "removed": 0},
        store_name="fileSearchStores/s", documents_in_store=399, files_embedded=399,
        chunks_estimated_total=2600, chunk_tokens=512, chunk_overlap=64,
        changes=[{"id": "1", "title": "T", "op": "added"}],
    )


def test_estimate_chunks_short_text_is_one_chunk():
    assert estimate_chunks("x" * 100, 512, 64) == 1


def test_estimate_chunks_exact_boundary():
    assert estimate_chunks("x" * (512 * 4), 512, 64) == 1


def test_estimate_chunks_grows_with_stride():
    # 750 tokens, chunk 100, overlap 20 -> 1 + ceil((750-100)/80) = 1 + 9
    assert estimate_chunks("x" * 3000, 100, 20) == 10


def test_summary_lines_include_counts():
    lines = "\n".join(sample_report().summary_lines())
    assert "added=1" in lines and "skipped=398" in lines
    assert "chunks_estimated=2600" in lines
    assert "ok: true" in lines


def test_write_report_writes_last_run_and_appends_history(tmp_path):
    first = write_report(tmp_path, sample_report())
    write_report(tmp_path, sample_report())
    assert first == tmp_path / "last-run.json"
    payload = json.loads(first.read_text(encoding="utf-8"))
    assert payload["counts"]["skipped"] == 398
    history = (tmp_path / "history.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(history) == 2
    assert json.loads(history[0])["run_at"] == "2026-12-26T02:00:00Z"


def test_report_to_dict_is_json_serialisable():
    assert json.dumps(sample_report().to_dict())
