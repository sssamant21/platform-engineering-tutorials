import logging
from unittest.mock import Mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goal import check_file, reached


@pytest.mark.parametrize("count, expected", [(1, False), (2, True), (3, True)])
def test_boundary(count, expected):
    assert reached(count, 2) is expected


@pytest.mark.parametrize("count, target", [(-1, 2), (True, 2), (0, 0), (1, False)])
def test_invalid(count, target):
    with pytest.raises(ValueError):
        reached(count, target)


@given(st.integers(min_value=1), st.integers(min_value=0))
def test_extra_books_keep_goal_reached(target, extra):
    assert reached(target + extra, target)


@pytest.fixture
def reading_list(tmp_path):
    path = tmp_path / "books.txt"
    path.write_text("Café\n  \nBlue Hills\n", encoding="utf-8")
    return path


def test_exact_goal(reading_list, caplog):
    notify = Mock()
    with caplog.at_level(logging.INFO, logger="goal"):
        assert check_file(reading_list, 2, notify)
    notify.assert_called_once_with("Goal reached")
    assert ("goal", logging.INFO, "Completed 2 books") in caplog.record_tuples


def test_below_goal(reading_list):
    notify = Mock()
    assert not check_file(reading_list, 3, notify)
    notify.assert_not_called()


def test_missing_file(tmp_path):
    notify = Mock()
    with pytest.raises(FileNotFoundError):
        check_file(tmp_path / "missing.txt", 2, notify)
    notify.assert_not_called()
