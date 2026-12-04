"""Validate the bundled RGB PNG and emit it using Python's standard library."""
import os
from pathlib import Path
import struct
import zlib

LIMIT = 1_048_576
SIGNATURE = b'\x89PNG\r\n\x1a\n'


def validate_png(data):
    """Accept a complete, non-interlaced 1024-square, 8-bit RGB PNG."""
    if len(data) > LIMIT or not data.startswith(SIGNATURE):
        raise ValueError('PNG signature or size is invalid')
    offset = 8
    header_seen = False
    ended = False
    idat_seen = False
    idat_closed = False
    compressed = bytearray()
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError('Truncated chunk')
        length, = struct.unpack_from('>I', data, offset)
        kind = data[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise ValueError('Truncated chunk payload')
        payload = data[offset + 8:end - 4]
        crc, = struct.unpack_from('>I', data, end - 4)
        if zlib.crc32(kind + payload) != crc:
            raise ValueError('Chunk checksum mismatch')
        if not all(65 <= c <= 90 or 97 <= c <= 122 for c in kind) or kind[2] & 32:
            raise ValueError('Invalid chunk type')
        if not header_seen and kind != b'IHDR':
            raise ValueError('IHDR must be first')
        if kind == b'IHDR':
            if header_seen or length != 13:
                raise ValueError('Invalid or repeated IHDR')
            if struct.unpack('>IIBBBBB', payload) != (1024, 1024, 8, 2, 0, 0, 0):
                raise ValueError('Expected 1024x1024 non-interlaced 8-bit RGB')
            header_seen = True
        elif kind == b'IDAT':
            if idat_closed:
                raise ValueError('Nonconsecutive IDAT chunks')
            idat_seen = True
            compressed.extend(payload)
        elif kind == b'IEND':
            if length or not idat_seen or end != len(data):
                raise ValueError('Invalid IEND or trailing data')
            ended = True
        else:
            if kind == b'PLTE':
                if idat_seen or not length or length % 3 or length > 768:
                    raise ValueError('Invalid palette')
            elif not kind[0] & 32:
                raise ValueError('Unknown critical chunk')
            if idat_seen:
                idat_closed = True
        offset = end
        if ended:
            break
    if not ended:
        raise ValueError('Missing IEND')
    expected = (1024 * 3 + 1) * 1024
    decoder = zlib.decompressobj()
    try:
        pixels = decoder.decompress(compressed, expected + 1)
    except zlib.error as exc:
        raise ValueError('Broken PNG compression') from exc
    if (len(pixels) != expected or not decoder.eof
            or decoder.unused_data or decoder.unconsumed_tail):
        raise ValueError('Incomplete or extra image data')
    if any(pixels[row * 3073] > 4 for row in range(1024)):
        raise ValueError('Invalid PNG scanline filter')


def main():
    source = Path(__file__).with_name('entry.png')
    # Reject an oversized bundled file before allocating its contents.
    if source.stat().st_size > LIMIT:
        raise ValueError('Bundled image exceeds 1 MiB')
    image = source.read_bytes()
    validate_png(image)
    output = Path(os.environ.get('MAKEFUN_OUTPUT_DIR', '/output'))
    output.mkdir(parents=True, exist_ok=True)
    (output / 'entry.png').write_bytes(image)


if __name__ == '__main__':
    main()
