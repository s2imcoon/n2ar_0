"""HWP(5.x) 파일에서 본문 텍스트를 추출한다. 양식 구조 분석용.

    pip install olefile
    python scripts/hwp_extract.py "보고서 서식.hwp" > 보고서.txt

HWP 5.0 공개 문서 기준: BodyText/SectionN 스트림(raw deflate 압축)의
HWPTAG_PARA_TEXT(태그 67) 레코드를 UTF-16LE 로 읽고, 인라인/확장 제어문자(8 wchar)를 건너뛴다.
표 셀 안의 문단도 같은 레코드로 저장되므로 함께 추출된다.
"""
from __future__ import annotations

import argparse
import struct
import sys
import zlib

HWPTAG_PARA_TEXT = 67
# 8 wchar(16바이트)를 차지하는 확장/인라인 제어문자
WIDE_CONTROLS = {1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}


def _para_text(raw: bytes) -> str:
    text = raw.decode("utf-16le", "ignore")
    out, i = [], 0
    while i < len(text):
        code = ord(text[i])
        if code < 32:
            if code == 9:
                out.append("\t")
            i += 8 if code in WIDE_CONTROLS else 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def extract_text(path: str) -> str:
    import olefile  # 선택 의존성

    with olefile.OleFileIO(path) as ole:
        compressed = bool(ole.openstream("FileHeader").read()[36] & 1)
        sections = sorted(
            (s for s in ole.listdir() if s[0] == "BodyText"),
            key=lambda s: int(s[1].replace("Section", "")),
        )
        lines: list[str] = []
        for sec in sections:
            data = ole.openstream(sec).read()
            if compressed:
                data = zlib.decompress(data, -15)
            pos = 0
            while pos < len(data):
                header = struct.unpack_from("<I", data, pos)[0]
                pos += 4
                tag, size = header & 0x3FF, (header >> 20) & 0xFFF
                if size == 0xFFF:
                    size = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                if tag == HWPTAG_PARA_TEXT:
                    lines.append(_para_text(data[pos:pos + size]))
                pos += size
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("hwp")
    args = parser.parse_args(argv)
    sys.stdout.write(extract_text(args.hwp) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
