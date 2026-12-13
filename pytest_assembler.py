import xml.etree.ElementTree as ET

import pytest
from assembler import Assembler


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
