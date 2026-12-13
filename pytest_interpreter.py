import runpy
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from assembler import Assembler
from interpreter import Interpreter, main


@pytest.fixture
def setup_binary_file(tmp_path):
    binary_file = tmp_path / "test.bin"
    result_file = tmp_path / "test_result.xml"
    return binary_file, result_file


def read_result(result_file):
    root = ET.parse(result_file).getroot()
    assert root.tag == "result"
    assert all(element.tag == "memory" for element in root)
    return {int(element.attrib["address"]): int(element.text) for element in root}


def test_load(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes([0x02, 0x1A, 0x1F, 0x00, 0x00]))
    interpreter = Interpreter(str(binary_file), str(result_file), "4:4")
    interpreter.interpret()
    assert len(interpreter.registers) == 16
    assert interpreter.registers[4] == 995
    assert read_result(result_file) == {4: 0}


def test_read(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes([0x6D, 0x96, 0x81, 0x12]))
    interpreter = Interpreter(str(binary_file), str(result_file), "813:813")
    interpreter.registers[10] = 1
    interpreter.memory[813] = 1000
    interpreter.interpret()
    assert interpreter.registers[4] == 1000
    assert read_result(result_file) == {813: 1000}


def test_write(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes([0x05, 0xFC, 0x18, 0x00, 0x00, 0x00]))
    interpreter = Interpreter(str(binary_file), str(result_file), "798:800")
    interpreter.registers[8] = 42
    interpreter.interpret()
    assert interpreter.memory[799] == 42
    assert interpreter.registers[8] == 42
    assert read_result(result_file) == {798: 0, 799: 42, 800: 0}


def test_pow(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes([0x31, 0x05, 0xBA, 0x00, 0x00, 0x00]))
    interpreter = Interpreter(str(binary_file), str(result_file), "372:372")
    interpreter.registers[10] = 2
    interpreter.memory[372] = 5
    interpreter.interpret()
    assert interpreter.registers[0] == 25
    assert read_result(result_file) == {372: 5}


@pytest.mark.parametrize("code", [
    b"\x02", b"\x6d\x96\x81", b"\x05\xfc\x18\x00\x00",
    b"\x31\x05\xba\x00\x00", b"\x02\x1a\x1f\x00\x00\x00",
    b"\x00", b"\x7f",
])
def test_invalid_bytecode(setup_binary_file, code):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(code)
    interpreter = Interpreter(binary_file, result_file, "0:0")
    with pytest.raises(ValueError):
        interpreter.interpret()
    assert not result_file.exists()


@pytest.mark.parametrize("boundaries", ["5:4", "-1:5", "0:4294967296", "4", "a:b", "1:2:3"])
def test_invalid_boundaries(setup_binary_file, boundaries):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(b"")
    with pytest.raises(ValueError):
        Interpreter(binary_file, result_file, boundaries)


def test_empty_program(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(b"")
    interpreter = Interpreter(binary_file, result_file, "20:22")
    interpreter.interpret()
    assert read_result(result_file) == {20: 0, 21: 0, 22: 0}


def test_register_and_memory_independence(tmp_path):
    asm_file = tmp_path / "test.asm"
    binary_file = tmp_path / "test.bin"
    result_file = tmp_path / "result.xml"
    asm_file.write_text("LOAD 2 4 77\nWRITE 5 4 4\nLOAD 2 4 12\nREAD 109 4 0 5\n", encoding="utf-8")
    Assembler(asm_file, binary_file).assemble()
    interpreter = Interpreter(binary_file, result_file, "4:4")
    interpreter.interpret()
    assert interpreter.registers[4] == 12
    assert interpreter.registers[5] == 77
    assert read_result(result_file) == {4: 77}


def test_max_memory_address(tmp_path):
    asm_file = tmp_path / "test.asm"
    binary_file = tmp_path / "test.bin"
    result_file = tmp_path / "result.xml"
    asm_file.write_text("LOAD 2 15 9\nWRITE 5 15 4294967295\nPOW 49 0 1 4294967295\n", encoding="utf-8")
    Assembler(asm_file, binary_file).assemble()
    interpreter = Interpreter(binary_file, result_file, "4294967294:4294967295")
    interpreter.interpret()
    assert interpreter.registers[1] == 1
    assert read_result(result_file) == {4294967294: 0, 4294967295: 9}


def test_read_address_overflow(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes([0x6D, 0x96, 0x81, 0x12]))
    interpreter = Interpreter(binary_file, result_file, "0:0")
    interpreter.registers[10] = 4294967295
    with pytest.raises(ValueError, match="Адрес чтения"):
        interpreter.interpret()
    assert not result_file.exists()


def test_vector_program(tmp_path):
    asm_file = Path(__file__).with_name("program.asm")
    binary_file = tmp_path / "program.bin"
    result_file = tmp_path / "result.xml"
    log_file = tmp_path / "log.xml"
    Assembler(asm_file, binary_file, log_file).assemble()
    interpreter = Interpreter(binary_file, result_file, "0:11")
    interpreter.interpret()
    expected = [2, 3, 4, 5, 6, 7, 8, 9, 1024, 125, 36, 7]
    assert read_result(result_file) == dict(enumerate(expected))
    assert interpreter.memory == dict(enumerate(expected))
    assert len(ET.parse(log_file).getroot()) == 43


@pytest.mark.parametrize("kind, diagnostic", [
    ("missing", "Ошибка:"),
    ("boundaries", "Диапазон памяти"),
    ("truncated", "Неполная инструкция"),
    ("opcode", "Неизвестный код операции"),
    ("collision", "разные пути"),
    ("missing-output-directory", "Ошибка:"),
])
def test_interpreter_cli_error(setup_binary_file, capsys, kind, diagnostic):
    binary_file, result_file = setup_binary_file
    boundaries = "0:0"
    if kind != "missing":
        binary_file.write_bytes(b"\x02" if kind == "truncated" else b"\x7f" if kind == "opcode" else b"")
    if kind == "boundaries":
        boundaries = "invalid"
    elif kind == "collision":
        result_file = binary_file
    elif kind == "missing-output-directory":
        result_file = result_file.parent / "missing" / result_file.name
    assert main([str(binary_file), str(result_file), boundaries]) == 1
    output = capsys.readouterr()
    assert output.out == "" and diagnostic in output.err
    if kind == "collision":
        assert binary_file.read_bytes() == b""
    else:
        assert not result_file.exists()


def test_interpreter_cli_success(setup_binary_file, capsys):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes.fromhex("021a1f0000") + bytes.fromhex("050200000000"))
    assert main([str(binary_file), str(result_file), "0:0"]) == 0
    output = capsys.readouterr()
    assert "Интерпретация выполнена успешно" in output.out
    assert output.err == ""
    assert read_result(result_file) == {0: 995}


@pytest.mark.parametrize("valid", [True, False])
def test_interpreter_entry_point(setup_binary_file, monkeypatch, capsys, valid):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes.fromhex("021a1f0000050200000000") if valid else b"\x02")
    script = Path(__file__).with_name("interpreter.py")
    monkeypatch.setattr(sys, "argv", [str(script), str(binary_file), str(result_file), "0:0"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(script), run_name="__main__")
    assert exc.value.code == (0 if valid else 1)
    output = capsys.readouterr()
    if valid:
        assert output.err == ""
        assert read_result(result_file) == {0: 995}
    else:
        assert output.out == "" and "Неполная инструкция" in output.err
        assert not result_file.exists()


def test_interpreter_missing_arguments(capsys):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
    assert capsys.readouterr().err


def test_read_max_offset_and_address(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes.fromhex("edffff3f"))
    interpreter = Interpreter(binary_file, result_file, "4294967295:4294967295")
    interpreter.registers[15] = 4294967295 - 32767
    interpreter.memory[4294967295] = 37
    interpreter.interpret()
    assert interpreter.registers[15] == 37
    assert read_result(result_file) == {4294967295: 37}


def test_read_uninitialized_memory(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes.fromhex("6d968112"))
    interpreter = Interpreter(binary_file, result_file, "812:812")
    interpreter.registers[4] = 99
    interpreter.interpret()
    assert interpreter.registers[4] == 0
    assert interpreter.memory == {}
    assert read_result(result_file) == {812: 0}


def test_invalid_instruction_preserves_result(setup_binary_file):
    binary_file, result_file = setup_binary_file
    binary_file.write_bytes(bytes.fromhex("021a1f0000") + b"\x00")
    previous = b"<result/>"
    result_file.write_bytes(previous)
    with pytest.raises(ValueError, match="смещению 5"):
        Interpreter(binary_file, result_file, "0:0").interpret()
    assert result_file.read_bytes() == previous
