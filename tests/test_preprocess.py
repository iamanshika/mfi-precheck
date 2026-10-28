import io
from pathlib import Path

import pytest
from PIL import Image

from agent import preprocess
from agent.preprocess import deskew, estimate_skew, prepare
from tests.test_generator import _lined_page

PAGE = (1137, 1568)


def tilted(angle):
    return _lined_page(PAGE).rotate(angle, resample=Image.BICUBIC, fillcolor=(80, 80, 80))


@pytest.mark.parametrize("angle", [-3.0, -1.5, -0.5, 0.5, 1.5, 2.5, 3.0])
def test_skew_is_found_and_removed(angle):
    assert abs(estimate_skew(tilted(angle)) - angle) <= 0.15
    out, applied = deskew(tilted(angle))
    assert out.size == PAGE and applied == pytest.approx(angle, abs=0.15)
    assert abs(estimate_skew(out)) <= 0.15


def test_a_near_level_page_is_left_alone():
    img = tilted(0.1)
    out, applied = deskew(img)
    assert applied == 0.0 and out is img


def test_prepare_sends_the_file_as_is_without_preprocessing(tmp_path):
    path = tmp_path / "p.png"
    tilted(2.0).save(path)
    data, media, angle = prepare(path, None)
    assert data == path.read_bytes() and media == "image/png" and angle is None
    data, media, angle = prepare(path, preprocess.PREPROCESS_VERSION)
    assert angle == pytest.approx(2.0, abs=0.15)
    assert Image.open(io.BytesIO(data)).size == PAGE
    with pytest.raises(ValueError, match="unknown preprocess"):
        prepare(path, "sharpen_v9")


def test_preprocessing_reads_only_the_image():
    source = Path(preprocess.__file__).read_text(encoding="utf-8")
    assert "label" not in source and "eval" not in source and "generator" not in source
