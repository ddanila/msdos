"""Generate single-byte OEM to UTF-16 and uppercase tables for LFN.EXE."""
from pathlib import Path


def table(values):
    rows = (values[i:i + 8] for i in range(0, len(values), 8))
    return "{\n" + "".join("    " + ", ".join(map(str, row)) + ",\n" for row in rows) + "}"


def mapping(number):
    codec = f"cp{number}"
    chars = bytes(range(128, 256)).decode(codec)
    upper = []
    for char in chars:
        value = char.upper().encode(codec, errors="ignore")
        # Dotless i has the ASCII letter I as its capital, but is another name.
        upper.append(value[0] if len(value) == 1 and value[0] >= 128 else char.encode(codec)[0])
    return f"{{{number}, {table(list(map(ord, chars)))}, {table(upper)}}}"


if __name__ == "__main__":
    pages = (437, 850, 866, 775)
    Path("OEM.INC").write_text(",\n".join(map(mapping, pages)) + "\n", encoding="ascii")
