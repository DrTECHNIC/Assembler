import runpy
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from assembler import Assembler, main


@pytest.fixture
def setup_files(tmp_path):
    asm_file = tmp_path / "test.asm"
    bin_file = tmp_path / "test.bin"
    log_file = tmp_path / "test_log.xml"
    return asm_file, bin_file, log_file


def test_load(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995\n")
    assembler = Assembler(str(asm_file), str(bin_file), str(log_file))
    assembler.assemble()
    with open(bin_file, "rb") as f:
        assert f.read() == bytes([0x02, 0x1A, 0x1F, 0x00, 0x00])


def test_read(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("READ 109 812 10 4\n")
    assembler = Assembler(str(asm_file), str(bin_file), str(log_file))
    assembler.assemble()
    with open(bin_file, "rb") as f:
        assert f.read() == bytes([0x6D, 0x96, 0x81, 0x12])


def test_write(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("WRITE 5 8 799\n")
    assembler = Assembler(str(asm_file), str(bin_file), str(log_file))
    assembler.assemble()
    with open(bin_file, "rb") as f:
        assert f.read() == bytes([0x05, 0xFC, 0x18, 0x00, 0x00, 0x00])


def test_pow(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("POW 49 10 0 372\n")
    assembler = Assembler(str(asm_file), str(bin_file), str(log_file))
    assembler.assemble()
    with open(bin_file, "rb") as f:
        assert f.read() == bytes([0x31, 0x05, 0xBA, 0x00, 0x00, 0x00])


def test_repeat_assembly(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995\n", encoding="utf-8")
    assembler = Assembler(asm_file, bin_file, log_file)
    assembler.assemble()
    asm_file.write_text("WRITE 5 8 799\n", encoding="utf-8")
    assembler.assemble()
    assert bin_file.read_bytes() == bytes([0x05, 0xFC, 0x18, 0, 0, 0])
    log = ET.parse(log_file).getroot()
    assert log.tag == "log"
    assert len(log) == 1
    assert log[0].tag == "WRITE"
    assert log[0].attrib == {"A": "5", "B": "8", "C": "799"}
    assert log[0].text == "05fc18000000"


def test_optional_log(setup_files):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995\n", encoding="utf-8")
    Assembler(asm_file, bin_file).assemble()
    assert bin_file.read_bytes() == bytes([0x02, 0x1A, 0x1F, 0, 0])
    assert not log_file.exists()


@pytest.mark.parametrize("line, diagnostic", [
    ("UNKNOWN 1", "неизвестная операция"),
    ("LOAD 2 4", "ожидает 3 аргумента"),
    ("LOAD 2 x 995", "LOAD"),
    ("LOAD 3 4 995", "Параметр A"),
    ("READ 109 32768 10 4", "Параметр B"),
    ("WRITE 5 8 4294967296", "Параметр C"),
    ("POW 49 10 0 -1", "Параметр D"),
])
def test_assembly_diagnostic(setup_files, capsys, line, diagnostic):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995\n" + line, encoding="utf-8")
    bin_file.write_bytes(b"previous binary")
    log_file.write_text("previous log", encoding="utf-8")
    assert main([str(asm_file), str(bin_file), "-l", str(log_file)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "Строка 2" in output.err and diagnostic in output.err
    assert bin_file.read_bytes() == b"previous binary"
    assert log_file.read_text(encoding="utf-8") == "previous log"


def test_cli_success_utf8_bom(setup_files, capsys):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995\n", encoding="utf-8-sig")
    assert main([str(asm_file), str(bin_file), "-l", str(log_file)]) == 0
    output = capsys.readouterr()
    assert "Ассемблирование выполнено успешно" in output.out
    assert output.err == ""
    assert bin_file.read_bytes() == bytes.fromhex("021a1f0000")
    assert ET.parse(log_file).getroot()[0].attrib == {"A": "2", "B": "4", "C": "995"}


@pytest.mark.parametrize("kind", ["missing", "invalid-utf8", "missing-output-directory"])
def test_assembler_io_error(setup_files, capsys, kind):
    asm_file, bin_file, log_file = setup_files
    if kind == "invalid-utf8":
        asm_file.write_bytes(b"\xff")
    elif kind == "missing-output-directory":
        asm_file.write_text("LOAD 2 4 995", encoding="utf-8")
        bin_file = bin_file.parent / "missing" / bin_file.name
    assert main([str(asm_file), str(bin_file)]) == 1
    output = capsys.readouterr()
    assert output.out == "" and "Ошибка:" in output.err


@pytest.mark.parametrize("collision", ["input-binary", "input-log", "binary-log"])
def test_assembler_path_collision(setup_files, capsys, collision):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995", encoding="utf-8")
    original = asm_file.read_bytes()
    if collision == "input-binary":
        bin_file = asm_file
    elif collision == "input-log":
        log_file = asm_file
    else:
        log_file = bin_file
    assert main([str(asm_file), str(bin_file), "-l", str(log_file)]) == 1
    output = capsys.readouterr()
    assert output.out == "" and "разные пути" in output.err
    assert asm_file.read_bytes() == original


@pytest.mark.parametrize("source, expected", [
    ("LOAD 2 0 0", "0200000000"),
    ("LOAD 2 15 134217727", "82ffffff3f"),
    ("READ 109 0 0 0", "6d000000"),
    ("READ 109 32767 15 15", "edffff3f"),
    ("WRITE 5 0 0", "050000000000"),
    ("WRITE 5 15 4294967295", "85ffffffff07"),
    ("POW 49 0 0 0", "310000000000"),
    ("POW 49 15 15 4294967295", "b1ffffffff7f"),
])
def test_instruction_field_boundaries(setup_files, source, expected):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text(source, encoding="utf-8")
    Assembler(asm_file, bin_file, log_file).assemble()
    assert bin_file.read_bytes() == bytes.fromhex(expected)
    instruction, *fields = source.split()
    root = ET.parse(log_file).getroot()
    assert root.tag == "log" and len(root) == 1
    assert root[0].tag == instruction
    assert root[0].attrib == dict(zip("ABCD", fields))
    assert root[0].text == expected


@pytest.mark.parametrize("source", [
    "LOAD 2 16 0", "LOAD 2 0 134217728", "LOAD 2 0 -1",
    "READ 109 0 16 0", "READ 109 0 0 16", "WRITE 5 16 0",
    "POW 49 16 0 0", "POW 49 0 16 0", "POW 49 0 0 4294967296",
])
def test_out_of_range_fields(setup_files, source):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text(source, encoding="utf-8")
    with pytest.raises(ValueError, match="Строка 1"):
        Assembler(asm_file, bin_file, log_file).assemble()
    assert not bin_file.exists()
    assert not log_file.exists()


@pytest.mark.parametrize("valid", [True, False])
def test_assembler_entry_point(setup_files, monkeypatch, capsys, valid):
    asm_file, bin_file, log_file = setup_files
    asm_file.write_text("LOAD 2 4 995" if valid else "LOAD 2 16 995", encoding="utf-8")
    script = Path(__file__).with_name("assembler.py")
    monkeypatch.setattr(sys, "argv", [str(script), str(asm_file), str(bin_file), "-l", str(log_file)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(script), run_name="__main__")
    assert exc.value.code == (0 if valid else 1)
    output = capsys.readouterr()
    if valid:
        assert output.err == ""
        assert bin_file.read_bytes() == bytes.fromhex("021a1f0000")
        assert ET.parse(log_file).getroot()[0].tag == "LOAD"
    else:
        assert output.out == "" and "Строка 1" in output.err
        assert not bin_file.exists() and not log_file.exists()


def test_assembler_missing_arguments(capsys):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
    assert capsys.readouterr().err
