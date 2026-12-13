import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


INSTRUCTION_SIZES = {2: 5, 109: 4, 5: 6, 49: 6}
MEMORY_SIZE = 1 << 32


class Interpreter:
    def __init__(self, path_to_binary_file, path_to_result_file, boundaries):
        self.path_result = path_to_result_file
        try:
            left, right = map(int, boundaries.split(':'))
        except ValueError as exc:
            raise ValueError("Диапазон памяти должен иметь формат левая:правая") from exc
        if not 0 <= left <= right < MEMORY_SIZE:
            raise ValueError("Границы памяти должны быть упорядочены и находиться в диапазоне 0–4294967295")
        self.boundaries = [left, right]
        self.registers = [0] * 16
        self.memory = {}
        binary_path = Path(path_to_binary_file)
        result_path = Path(path_to_result_file)
        if binary_path.resolve() == result_path.resolve() or (
            binary_path.exists() and result_path.exists() and binary_path.samefile(result_path)
        ):
            raise ValueError("Бинарный файл и файл результата должны иметь разные пути.")
        self.byte_code = binary_path.read_bytes()

    def interpret(self):
        """Исполняет машинные команды и выгружает указанный диапазон памяти."""
        position = 0
        while position < len(self.byte_code):
            opcode = self.byte_code[position] & 0x7F
            size = INSTRUCTION_SIZES.get(opcode)
            if size is None:
                raise ValueError(f"Неизвестный код операции {opcode} по смещению {position}")
            if position + size > len(self.byte_code):
                raise ValueError(f"Неполная инструкция по смещению {position}")
            instruction = int.from_bytes(self.byte_code[position:position + size], byteorder="little")
            match opcode:
                case 2:
                    self.load(instruction)
                case 109:
                    self.read(instruction)
                case 5:
                    self.write(instruction)
                case 49:
                    self.pow(instruction)
            position += size

        result_root = ET.Element("result")
        for address in range(self.boundaries[0], self.boundaries[1] + 1):
            element = ET.SubElement(result_root, "memory", address=str(address))
            element.text = str(self.memory.get(address, 0))
        ET.indent(result_root, space="\t")
        ET.ElementTree(result_root).write(self.path_result, encoding="utf-8", xml_declaration=True)

    def load(self, instruction):
        B = (instruction >> 7) & 0xF
        C = (instruction >> 11) & ((1 << 27) - 1)
        self.registers[B] = C

    def read(self, instruction):
        B = (instruction >> 7) & ((1 << 15) - 1)
        C = (instruction >> 22) & 0xF
        D = (instruction >> 26) & 0xF
        address = self.registers[C] + B
        if not 0 <= address < MEMORY_SIZE:
            raise ValueError("Адрес чтения находится вне памяти УВМ")
        self.registers[D] = self.memory.get(address, 0)

    def write(self, instruction):
        B = (instruction >> 7) & 0xF
        C = (instruction >> 11) & (MEMORY_SIZE - 1)
        self.memory[C] = self.registers[B]

    def pow(self, instruction):
        B = (instruction >> 7) & 0xF
        C = (instruction >> 11) & 0xF
        D = (instruction >> 15) & (MEMORY_SIZE - 1)
        self.registers[C] = self.memory.get(D, 0) ** self.registers[B]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Интерпретатор учебной виртуальной машины")
    parser.add_argument("bin_file", help="Входной файл (*.bin)")
    parser.add_argument("res_file", help="Выходной файл (*.xml)")
    parser.add_argument("boundaries", help="Границы памяти в формате: <левая>:<правая>")
    args = parser.parse_args(argv)
    try:
        Interpreter(args.bin_file, args.res_file, args.boundaries).interpret()
    except (OSError, ValueError, OverflowError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    print(f"Интерпретация выполнена успешно. Результаты сохранены в {args.res_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
