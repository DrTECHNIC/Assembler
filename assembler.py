import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


class Assembler:
    def __init__(self, path_to_code_file, path_to_binary_file, path_to_log_file=None):
        self.path_binary = path_to_binary_file
        self.path_code = path_to_code_file
        self.path_log = path_to_log_file
        self.bytes = []
        self.log_root = ET.Element("log")

    def assemble(self):
        """Проверяет исходную программу, затем записывает машинный код и лог."""
        paths = [Path(self.path_code), Path(self.path_binary)]
        if self.path_log is not None:
            paths.append(Path(self.path_log))
        for index, path in enumerate(paths):
            for other in paths[:index]:
                if path.resolve() == other.resolve() or (
                    path.exists() and other.exists() and path.samefile(other)
                ):
                    raise ValueError("Входной файл, бинарный файл и лог должны иметь разные пути.")

        self.bytes = []
        self.log_root = ET.Element("log")
        commands = {"LOAD": (self.load, 3), "READ": (self.read, 4),
                    "WRITE": (self.write, 3), "POW": (self.pow, 4)}
        with open(self.path_code, encoding="utf-8-sig") as code:
            for line_number, line in enumerate(code, start=1):
                if not line.strip():
                    continue
                command, *args = line.split()
                if command not in commands:
                    raise SyntaxError(f"Строка {line_number}: неизвестная операция {command}.")
                encode, count = commands[command]
                if len(args) != count:
                    raise SyntaxError(f"Строка {line_number}: {command} ожидает {count} аргумента.")
                try:
                    operands = [int(arg) for arg in args]
                    self.bytes.append(encode(*operands))
                except ValueError as exc:
                    raise ValueError(f"Строка {line_number}: {command}: {exc}") from exc
        Path(self.path_binary).write_bytes(b"".join(self.bytes))
        if self.path_log is not None:
            ET.indent(self.log_root, space="\t")
            ET.ElementTree(self.log_root).write(self.path_log, encoding="utf-8", xml_declaration=True)

    def _encode(self, command, opcode, size, fields, widths):
        """Проверяет поля, упаковывает их от младших битов к старшим и добавляет запись в лог."""
        if fields[0] != opcode:
            raise ValueError(f"Параметр A должен быть равен {opcode}.")
        bits = opcode
        shift = 7
        for name, value, width in zip("BCD", fields[1:], widths):
            maximum = (1 << width) - 1
            if not 0 <= value <= maximum:
                raise ValueError(f"Параметр {name} должен быть в диапазоне от 0 до {maximum}.")
            bits |= value << shift
            shift += width
        instruction = bits.to_bytes(size, byteorder="little")
        attributes = {name: str(value) for name, value in zip("ABCD", fields)}
        ET.SubElement(self.log_root, command, attributes).text = instruction.hex()
        return instruction

    def load(self, A, B, C):
        return self._encode("LOAD", 2, 5, (A, B, C), (4, 27))

    def read(self, A, B, C, D):
        return self._encode("READ", 109, 4, (A, B, C, D), (15, 4, 4))

    def write(self, A, B, C):
        return self._encode("WRITE", 5, 6, (A, B, C), (4, 32))

    def pow(self, A, B, C, D):
        return self._encode("POW", 49, 6, (A, B, C, D), (4, 4, 32))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ассемблер учебной виртуальной машины")
    parser.add_argument("asm_file", help="Входной файл (*.asm)")
    parser.add_argument("bin_file", help="Выходной файл (*.bin)")
    parser.add_argument("-l", "--log_file", help="Лог-файл (*.xml)")
    args = parser.parse_args(argv)
    try:
        Assembler(args.asm_file, args.bin_file, args.log_file).assemble()
    except (OSError, SyntaxError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    print(f"Ассемблирование выполнено успешно. Выходной файл: {args.bin_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
