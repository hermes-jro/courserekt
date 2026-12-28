"""Regression checks for the newest bundled CourseReg dataset."""

import unittest

from src.history.api import get_all_data, get_latest_year_and_sem_with_data


class LatestDataTestCase(unittest.TestCase):
    def test_latest_dataset_is_complete(self) -> None:
        year, semester = get_latest_year_and_sem_with_data()
        self.assertGreaterEqual((year, semester), ("2627", "1"))
        undergraduate = get_all_data(year, semester, "ug")
        graduate = get_all_data(year, semester, "gd")
        # A truncated or misparsed report yields far fewer courses.
        self.assertGreater(len(undergraduate), 1000)
        self.assertGreater(len(graduate), 700)
        self.assertTrue(any(course["code"] == "CS2100" for course in undergraduate))


if __name__ == "__main__":
    unittest.main()
