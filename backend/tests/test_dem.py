# -*- coding: utf-8 -*-
"""DEM 预览/渲染 + 空域图层 纯函数级单测（stdlib unittest，零外部依赖）。

不依赖真实文件：asc 用文本流、hgt/tif 用构造的最小字节流喂给读取器。
运行：cd backend && python3 -m unittest discover -s tests -v
"""
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import dem  # noqa: E402


class TempFileMixin:
    def tmp(self, suffix, data=None):
        fd, p = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        if data is not None:
            mode = "wb" if isinstance(data, bytes) else "w"
            with open(p, mode, **({} if isinstance(data, bytes)
                                  else {"encoding": "utf-8"})) as f:
                f.write(data)
        self.addCleanup(os.remove, p)
        return p


class TestParseAsc(TempFileMixin, unittest.TestCase):
    def test_header_and_bbox(self):
        p = self.tmp(".asc", "ncols 3\nnrows 2\ncellsize 1\n"
                             "xllcorner 10\nyllcorner 20\nnodata_value -9999\n"
                             "1 2 3 4 5 6\n")
        info, bbox = dem._parse_asc(p)
        self.assertEqual(info["cols"], 3)
        self.assertEqual(info["rows"], 2)
        self.assertEqual(bbox, [10.0, 20.0, 13.0, 22.0])


class TestReadAscGrid(TempFileMixin, unittest.TestCase):
    def test_round_trip(self):
        p = self.tmp(".asc", "ncols 2\nnrows 2\ncellsize 1\n"
                             "xllcorner 0\nyllcorner 0\nnodata_value -9999\n"
                             "1 2 3 -9999\n")
        grid, nodata = dem._read_asc_grid(p)
        self.assertEqual(grid, [[1.0, 2.0], [3.0, -9999.0]])
        self.assertEqual(nodata, -9999.0)


class TestReadHgtGrid(TempFileMixin, unittest.TestCase):
    def test_big_endian_int16(self):
        vals = [10, 20, 30, 40, 50, 60, 70, 80, 90]
        p = self.tmp(".hgt", struct.pack(">%dh" % len(vals), *vals))
        grid, nodata = dem._read_hgt_grid(p)
        self.assertEqual(grid, [[10, 20, 30], [40, 50, 60], [70, 80, 90]])
        self.assertEqual(nodata, -32768.0)


def _make_minimal_tiff(width, height, bits=16, sample_fmt=2, compression=1):
    """构造最小未压缩单波段 GeoTIFF 字节流。"""
    e = "<"
    npx = width * height
    code = {16: "h" if sample_fmt == 2 else "H",
            32: "f" if sample_fmt == 3 else "i" if sample_fmt == 2 else "I"}[bits]
    data = struct.pack(e + "%d%s" % (npx, code),
                       *[100 + i % 50 for i in range(npx)])
    entries = [
        (256, 3, 1, width),        # ImageWidth
        (257, 3, 1, height),       # ImageLength
        (258, 3, 1, bits),         # BitsPerSample
        (259, 3, 1, compression),  # Compression
        (273, 4, 1, 0),            # StripOffsets（占位）
        (277, 3, 1, 1),            # SamplesPerPixel
        (278, 3, 1, height),       # RowsPerStrip
        (279, 4, 1, len(data)),    # StripByteCounts
        (339, 3, 1, sample_fmt),   # SampleFormat
    ]
    n = len(entries)
    strip_off = 8 + 2 + n * 12 + 4  # 数据紧跟 IFD
    ifd = struct.pack("<H", n)
    for tag, typ, cnt, val in entries:
        ifd += struct.pack("<HHI", tag, typ, cnt)
        ifd += struct.pack("<I", strip_off if tag == 273 else val)
    ifd += struct.pack("<I", 0)
    return b"II" + struct.pack("<H", 42) + struct.pack("<I", 8) + ifd + data


class TestReadTiffGrid(TempFileMixin, unittest.TestCase):
    def test_uncompressed_int16(self):
        p = self.tmp(".tif", _make_minimal_tiff(2, 2))
        grid, nodata = dem._read_tiff_grid(p)
        self.assertEqual(len(grid), 2)
        self.assertEqual(grid[0][0], 100)
        self.assertEqual(nodata, -32768.0)

    def test_uncompressed_float32_nan_nodata(self):
        p = self.tmp(".tif", _make_minimal_tiff(2, 1, bits=32, sample_fmt=3))
        grid, nodata = dem._read_tiff_grid(p)
        self.assertEqual(len(grid[0]), 2)
        self.assertNotEqual(nodata, nodata)  # NaN

    def test_compressed_returns_none(self):
        p = self.tmp(".tif", _make_minimal_tiff(2, 2, compression=5))
        grid, _ = dem._read_tiff_grid(p)
        self.assertIsNone(grid)


class TestDownsample(TempFileMixin, unittest.TestCase):
    def test_stats(self):
        grid = [[0.0, 100.0], [200.0, 300.0]]
        rows, vmin, vmax = dem._downsample(grid, -9999.0, 128)
        self.assertEqual(vmin, 0.0)
        self.assertEqual(vmax, 300.0)
        self.assertEqual(len(rows), 2)

    def test_nodata_ignored_in_stats(self):
        rows, vmin, vmax = dem._downsample([[5.0, -9999.0]], -9999.0, 128)
        self.assertEqual(vmin, 5.0)
        self.assertEqual(vmax, 5.0)
        self.assertEqual(rows[0][1], (0.0, False))  # 空块


class TestColorize(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(dem._colorize(0.0), (66, 140, 92))
        self.assertEqual(dem._colorize(1.0), (238, 234, 226))

    def test_monotonic_brightness(self):
        a, b = dem._colorize(0.4), dem._colorize(0.6)
        self.assertLess(sum(a), sum(b))


class TestPngBytes(unittest.TestCase):
    def test_signature(self):
        img = dem._png_bytes(1, 1, [bytearray([10, 20, 30])])
        self.assertEqual(img[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(img[-8:-4], b"IEND")  # 末尾为 IEND + CRC
        self.assertEqual(zlib.decompress(img[41:-12]), b"\x00\x0a\x14\x1e")


class TestAirspace(unittest.TestCase):
    def test_missing_file_returns_empty(self):
        from app import airspace
        old = airspace.CFG["airspace_file"]
        airspace.CFG["airspace_file"] = "/nonexistent/airspace.geojson"
        try:
            out = airspace.airspace_layer()
            self.assertEqual(out["ok"], 1)
            self.assertEqual(out["features"], [])
        finally:
            airspace.CFG["airspace_file"] = old

    def test_load_sample(self):
        p = os.path.join(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))), "data", "airspace.geojson")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                feats = json.load(f)["features"]
            self.assertGreaterEqual(len(feats), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
