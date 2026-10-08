# -*- coding: utf-8 -*-
"""数据融合 WKT→GeoJSON 转换纯函数级单测（stdlib unittest，零外部依赖）。

覆盖常规 2D/Z 类型、GEOS 常见输出形态（MULTIPOINT 双括号）、非法文本，
以及矢量落盘文件的旧文件清理逻辑。运行：
cd backend && python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import integrate  # noqa: E402


class WktToGeojsonTest(unittest.TestCase):
    def test_point(self):
        g = integrate.wkt_to_geojson("POINT (116.3 39.9)")
        self.assertEqual(g, {"type": "Point", "coordinates": [116.3, 39.9]})

    def test_point_z(self):
        g = integrate.wkt_to_geojson("POINT Z (116.3 39.9 100)")
        self.assertEqual(g["coordinates"], [116.3, 39.9, 100.0])

    def test_linestring(self):
        g = integrate.wkt_to_geojson("LINESTRING (0 0, 10 10)")
        self.assertEqual(g["coordinates"], [[0.0, 0.0], [10.0, 10.0]])

    def test_polygon_closed_ring(self):
        g = integrate.wkt_to_geojson(
            "POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))")
        self.assertEqual(g["type"], "Polygon")
        self.assertEqual(len(g["coordinates"][0]), 5)

    def test_polygon_with_hole(self):
        g = integrate.wkt_to_geojson(
            "POLYGON ((0 0, 10 0, 10 10, 0 10, 0 0), (2 2, 4 2, 4 4, 2 4, 2 2))")
        self.assertEqual(len(g["coordinates"]), 2)

    def test_multipoint_double_parens(self):
        # GEOS 输出形态 "((x y), (x y))"
        g = integrate.wkt_to_geojson("MULTIPOINT ((1 2), (3 4))")
        self.assertEqual(g["coordinates"], [[1.0, 2.0], [3.0, 4.0]])

    def test_multipoint_bare(self):
        g = integrate.wkt_to_geojson("MULTIPOINT (1 2, 3 4)")
        self.assertEqual(g["coordinates"], [[1.0, 2.0], [3.0, 4.0]])

    def test_multilinestring(self):
        g = integrate.wkt_to_geojson("MULTILINESTRING ((0 0, 1 1), (2 2, 3 3))")
        self.assertEqual(len(g["coordinates"]), 2)

    def test_multipolygon(self):
        g = integrate.wkt_to_geojson(
            "MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)), ((5 5, 6 5, 6 6, 5 5)))")
        self.assertEqual(len(g["coordinates"]), 2)
        self.assertEqual(len(g["coordinates"][0][0]), 4)

    def test_invalid(self):
        for bad in ("", None, "POLYGON (", "TEXT (1 2)", "123"):
            with self.assertRaises(ValueError):
                integrate.wkt_to_geojson(bad)


class WriteVectorFileTest(unittest.TestCase):
    def test_write_and_cleanup(self):
        old_dir = integrate.CFG["vector_dir"]
        tmp = tempfile.mkdtemp()
        integrate.CFG["vector_dir"] = tmp
        try:
            feat = {"id": 7, "name": "测试围栏",
                    "wkt": "POLYGON ((0 0, 1 0, 1 1, 0 0))"}
            p1 = integrate._write_vector_file(7, feat)
            p2 = integrate._write_vector_file(7, feat)
            self.assertTrue(os.path.isfile(p2))
            # 同一要素旧文件被清理，仅剩最新一份
            self.assertEqual([f for f in os.listdir(tmp)
                              if f.startswith("feature_7_")], [os.path.basename(p2)])
            with open(p2, encoding="utf-8") as f:
                fc = json.load(f)
            self.assertEqual(fc["features"][0]["properties"]["name"], "测试围栏")
            self.assertEqual(fc["features"][0]["geometry"]["type"], "Polygon")
        finally:
            integrate.CFG["vector_dir"] = old_dir


if __name__ == "__main__":
    unittest.main()
