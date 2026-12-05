"""Tests for Phase 5 TXT/CSV Processor (Excel -> CSV -> #~# TXT with zero trailing spaces)."""

from datetime import datetime

import openpyxl

from epfo_assistant.application.txt_processor_service import TxtProcessorService
from epfo_assistant.domain.models import TxtProcessOptions
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import OpenPyxlExcelAdapter
from epfo_assistant.infrastructure.files.txt_processor_adapter import TxtProcessorAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.ui.tabs.txt_processor_tab import TxtProcessorTab


def test_excel_to_txt_removes_header_and_no_trailing_spaces(tmp_path) -> None:
    xlsx_path = tmp_path / "UBR20261205.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "New UAN"
    ws.append(["UAN", "memberName", "DOB", "GENDER", "nationality"])
    ws.append(["102010484690", "Bibek Ganguly ", datetime(2002, 1, 13), "M", "INDIAN "])
    ws.append(["102068169527", "Anita Devi", datetime(2007, 6, 15), "F", "INDIAN"])
    wb.save(xlsx_path)

    service = TxtProcessorService(
        excel_adapter=OpenPyxlExcelAdapter(),
        txt_adapter=TxtProcessorAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "test.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_txt_logger"),
    )

    out_path = service.default_output_path(str(xlsx_path))
    assert out_path.endswith("UBR20261205.txt")

    opts = TxtProcessOptions(
        remove_header_mode="auto",
        separator="#~#",
        encoding="utf-8",
        save_intermediate_csv=True,
    )
    result = service.save_txt(str(xlsx_path), out_path, opts, sheet_name="New UAN")

    assert result.line_count == 2
    assert result.removed_header_lines == 1
    assert result.csv_path is not None

    raw_bytes = (tmp_path / "UBR20261205.txt").read_bytes()
    assert not raw_bytes.endswith((b" ", b"\t", b"\n", b"\r"))

    lines = raw_bytes.decode("utf-8").split("\n")
    assert lines[0] == "102010484690#~#Bibek Ganguly#~#13/01/2002#~#M#~#INDIAN"
    assert lines[1] == "102068169527#~#Anita Devi#~#15/06/2007#~#F#~#INDIAN"
    for ln in lines:
        assert ln == ln.rstrip()

    # Masked logging check
    log_text = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "102010484690" not in log_text


def test_csv_remove_n_header_lines(tmp_path) -> None:
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(
        "Title Row\nUAN,memberName,wages\n102010484690,Bibek Ganguly,15000\n",
        encoding="utf-8",
    )

    service = TxtProcessorService(
        excel_adapter=OpenPyxlExcelAdapter(),
        txt_adapter=TxtProcessorAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "test2.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_csv_logger"),
    )

    preview = service.build_preview(
        str(csv_path),
        TxtProcessOptions(remove_header_mode="count", header_lines_count=2),
    )
    assert preview.removed_header_lines == 2
    assert preview.lines == ["102010484690#~#Bibek Ganguly#~#15000"]


def test_txt_processor_tab_ui_smoke(qtbot, tmp_path) -> None:
    service = TxtProcessorService(
        excel_adapter=OpenPyxlExcelAdapter(),
        txt_adapter=TxtProcessorAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "ui.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_txt_ui"),
    )
    tab = TxtProcessorTab(service=service)
    qtbot.addWidget(tab)

    assert tab.select_file_btn.text() == "Select File"
    assert tab.process_btn.text() == "Process && Preview"
    assert tab.save_btn.text() == "Save TXT && Continue"
