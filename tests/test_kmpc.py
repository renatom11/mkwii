"""Tests for tools/kmpc.py.

These cover the text/binary contract only: layout sizes, the header, round
trips and the validator.  They cannot tell you whether a track plays correctly -
that needs Dolphin.
"""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import kmpc  # noqa: E402

TEMPLATE = os.path.join(os.path.dirname(__file__), "..", "src", "kmp", "course.kmp.txt")

MINIMAL = """
[KTPT]
entry
  pos = 0, 100, 0
  rot = 0, 0, 0
  player = -1
[CKPT]
entry
  left = -800, 0
  right = 800, 0
  respawn = 0
  type = 0
  prev = -
  next = -
[CKPH]
entry
  start = 0
  length = 1
  prev = 0
  next = 0
[JGPT]
entry
  pos = 0, 300, 0
  rot = 0, 0, 0
  id = 0
  range = -1
[CAME]
@opening_index = 0
entry
  type = 0
[STGI]
entry
  lap_count = 3
"""


class TestLayout(unittest.TestCase):
    def test_entry_sizes_match_the_kmp_format(self):
        expected = {
            "KTPT": 28, "ENPT": 20, "ENPH": 16, "ITPT": 20, "ITPH": 16,
            "CKPT": 20, "CKPH": 16, "GOBJ": 60, "POTI": 16, "AREA": 48,
            "CAME": 72, "JGPT": 28, "CNPT": 28, "MSPT": 28, "STGI": 12,
        }
        for section, size in expected.items():
            self.assertEqual(kmpc.entry_size(section), size, section)

    def test_section_order_is_fixed(self):
        self.assertEqual(kmpc.SECTION_ORDER[0], "KTPT")
        self.assertEqual(kmpc.SECTION_ORDER[-1], "STGI")
        self.assertEqual(len(kmpc.SECTION_ORDER), 15)

    def test_header(self):
        blob = kmpc.encode(kmpc.parse_text(MINIMAL))
        magic, size, count, header_size, version = struct.unpack_from(">4sIHHI", blob)
        self.assertEqual(magic, b"RKMD")
        self.assertEqual(size, len(blob))
        self.assertEqual(count, 15)
        self.assertEqual(header_size, 0x4C)
        self.assertEqual(version, 2520)

    def test_every_section_is_present_and_in_order(self):
        blob = kmpc.encode(kmpc.parse_text(MINIMAL))
        header_size = struct.unpack_from(">H", blob, 10)[0]
        offsets = struct.unpack_from(">15I", blob, 0x10)
        found = [blob[header_size + o:header_size + o + 4].decode() for o in offsets]
        self.assertEqual(found, kmpc.SECTION_ORDER)


class TestRoundTrip(unittest.TestCase):
    def assert_round_trips(self, text):
        first = kmpc.encode(kmpc.parse_text(text))
        second = kmpc.encode(kmpc.parse_text(kmpc.to_text(kmpc.decode(first))))
        self.assertEqual(first, second)
        return first

    def test_minimal(self):
        self.assert_round_trips(MINIMAL)

    def test_template_track(self):
        with open(TEMPLATE) as fh:
            self.assert_round_trips(fh.read())

    def test_template_track_is_valid(self):
        with open(TEMPLATE) as fh:
            errors, warnings = kmpc.check(kmpc.parse_text(fh.read()))
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_floats_survive_a_round_trip(self):
        text = MINIMAL.replace("pos = 0, 100, 0", "pos = 1234.5677, -0.125, 98765.4")
        blob = self.assert_round_trips(text)
        kmp = kmpc.decode(blob)
        pos = kmp.sections["KTPT"][0]["pos"]
        self.assertAlmostEqual(pos[0], 1234.5677, places=3)
        self.assertEqual(pos[1], -0.125)

    def test_poti_routes_nest(self):
        text = MINIMAL + """
[POTI]
route
  smooth = on
  cyclic = off
  point
    pos = 1, 2, 3
  point
    pos = 4, 5, 6
    setting1 = 7
"""
        kmp = kmpc.decode(self.assert_round_trips(text))
        self.assertEqual(len(kmp.routes), 1)
        self.assertEqual(kmp.routes[0]["smooth"], 1)
        self.assertEqual(kmp.routes[0]["cyclic"], 0)
        self.assertEqual(len(kmp.routes[0]["points"]), 2)
        self.assertEqual(kmp.routes[0]["points"][1]["setting1"], 7)

    def test_poti_header_counts_total_points(self):
        text = MINIMAL + """
[POTI]
route
  point
    pos = 0, 0, 0
  point
    pos = 1, 1, 1
route
  point
    pos = 2, 2, 2
"""
        blob = kmpc.encode(kmpc.parse_text(text))
        header_size = struct.unpack_from(">H", blob, 10)[0]
        poti = header_size + struct.unpack_from(">15I", blob, 0x10)[8]
        routes, total_points = struct.unpack_from(">HH", blob, poti + 4)
        self.assertEqual((routes, total_points), (2, 3))

    def test_stgi_speed_factor_keeps_the_high_16_bits(self):
        text = MINIMAL.replace("lap_count = 3", "lap_count = 3\n  speed_factor = 1.5")
        kmp = kmpc.decode(kmpc.encode(kmpc.parse_text(text)))
        self.assertEqual(kmp.sections["STGI"][0]["speed_factor"], 1.5)


class TestTextSyntax(unittest.TestCase):
    def test_dash_means_no_link(self):
        kmp = kmpc.parse_text(MINIMAL)
        self.assertEqual(kmp.sections["CKPT"][0]["prev"], kmpc.NONE8)
        self.assertEqual(kmp.sections["CKPH"][0]["prev"], [0, 255, 255, 255, 255, 255])

    def test_enums_and_hex(self):
        text = MINIMAL.replace(
            "lap_count = 3",
            "lap_count = 5\n  pole_position = right\n  flare_color = 0xff, 0, 0, 0x4b")
        stgi = kmpc.parse_text(text).sections["STGI"][0]
        self.assertEqual((stgi["lap_count"], stgi["pole_position"]), (5, 1))
        self.assertEqual(stgi["flare_color"], [255, 0, 0, 0x4B])

    def test_comments_and_blank_lines_are_ignored(self):
        text = MINIMAL.replace("[STGI]", "# a comment\n\n[STGI]  # trailing\n")
        self.assertEqual(kmpc.parse_text(text).count("STGI"), 1)

    def test_unknown_field_is_an_error(self):
        with self.assertRaises(kmpc.KmpError) as raised:
            kmpc.parse_text("[KTPT]\nentry\n  postion = 0, 0, 0\n")
        self.assertIn("no field 'postion'", str(raised.exception))

    def test_field_before_entry_is_an_error(self):
        with self.assertRaises(kmpc.KmpError):
            kmpc.parse_text("[KTPT]\n  pos = 0, 0, 0\n")

    def test_wrong_vector_length_is_an_error(self):
        with self.assertRaises(kmpc.KmpError):
            kmpc.parse_text("[KTPT]\nentry\n  pos = 0, 0\n")


class TestCheck(unittest.TestCase):
    def errors_for(self, text):
        return kmpc.check(kmpc.parse_text(text))[0]

    def test_minimal_track_passes(self):
        self.assertEqual(self.errors_for(MINIMAL), [])

    def test_missing_lap_trigger(self):
        # only the checkpoint's type, not the camera's
        errors = self.errors_for(
            MINIMAL.replace("  type = 0\n  prev", "  type = -\n  prev"))
        self.assertTrue(any("type 0" in e for e in errors), errors)

    def test_respawn_out_of_range(self):
        errors = self.errors_for(MINIMAL.replace("respawn = 0", "respawn = 4"))
        self.assertTrue(any("JGPT" in e for e in errors), errors)

    def test_group_longer_than_its_point_section(self):
        errors = self.errors_for(MINIMAL.replace("length = 1", "length = 9"))
        self.assertTrue(any("only 1 points exist" in e for e in errors), errors)

    def test_group_link_out_of_range(self):
        errors = self.errors_for(MINIMAL.replace("next = 0\n[JGPT]", "next = 3\n[JGPT]"))
        self.assertTrue(any("references group 3" in e for e in errors), errors)

    def test_zero_width_checkpoint(self):
        errors = self.errors_for(MINIMAL.replace("right = 800, 0", "right = -800, 0"))
        self.assertTrue(any("zero width" in e for e in errors), errors)

    def test_two_stgi_entries(self):
        errors = self.errors_for(MINIMAL + "\n[STGI]\nentry\n  lap_count = 3\n")
        self.assertTrue(any("exactly one entry" in e for e in errors), errors)

    def test_opening_camera_index_out_of_range(self):
        errors = self.errors_for(MINIMAL.replace("@opening_index = 0",
                                                 "@opening_index = 2"))
        self.assertTrue(any("opening_index" in e for e in errors), errors)

    def test_object_id_zero(self):
        errors = self.errors_for(MINIMAL + "\n[GOBJ]\nentry\n  id = 0\n  pos = 0,0,0\n")
        self.assertTrue(any("object id 0" in e for e in errors), errors)

    def test_checkpoint_types_must_ascend(self):
        text = MINIMAL.replace(
            "[CKPH]",
            "entry\n  left = -800, 100\n  right = 800, 100\n  type = 0\n[CKPH]"
        ).replace("length = 1", "length = 2")
        self.assertTrue(any("unique and ascending" in e for e in self.errors_for(text)))

    def test_missing_start_position(self):
        errors = self.errors_for(MINIMAL.replace("[KTPT]\nentry\n  pos = 0, 100, 0\n"
                                                 "  rot = 0, 0, 0\n  player = -1\n", ""))
        self.assertTrue(any("no start position" in e for e in errors), errors)


class TestDecode(unittest.TestCase):
    def test_rejects_a_non_kmp_file(self):
        with self.assertRaises(kmpc.KmpError):
            kmpc.decode(b"U\xaa8-" + b"\x00" * 64)

    def test_rejects_a_truncated_header(self):
        with self.assertRaises(kmpc.KmpError):
            kmpc.decode(b"RKMD")


if __name__ == "__main__":
    unittest.main()
