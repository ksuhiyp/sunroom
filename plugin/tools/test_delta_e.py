# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""CIEDE2000 and the visible share of two renders (BL-135, the settings review)."""
import numpy as np
import pytest
from PIL import Image

import delta_e

# G. Sharma, W. Wu, E. N. Dalal, "The CIEDE2000 color-difference formula: implementation notes, supplementary test
# data, and mathematical observations", Color Res. Appl. 30 (2005), Table 1: the 34 pairs, in the paper's order, with
# the published difference to 4 decimals.
SHARMA_PAIRS = [
    ((50.0000, 2.6772, -79.7751), (50.0000, 0.0000, -82.7485), 2.0425),
    ((50.0000, 3.1571, -77.2803), (50.0000, 0.0000, -82.7485), 2.8615),
    ((50.0000, 2.8361, -74.0200), (50.0000, 0.0000, -82.7485), 3.4412),
    ((50.0000, -1.3802, -84.2814), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -1.1848, -84.8006), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -0.9009, -85.5211), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, 0.0000, 0.0000), (50.0000, -1.0000, 2.0000), 2.3669),
    ((50.0000, -1.0000, 2.0000), (50.0000, 0.0000, 0.0000), 2.3669),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0009), 7.1792),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0010), 7.1792),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0011), 7.2195),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0012), 7.2195),
    ((50.0000, -0.0010, 2.4900), (50.0000, 0.0009, -2.4900), 4.8045),
    ((50.0000, -0.0010, 2.4900), (50.0000, 0.0010, -2.4900), 4.8045),
    ((50.0000, -0.0010, 2.4900), (50.0000, 0.0011, -2.4900), 4.7461),
    ((50.0000, 2.5000, 0.0000), (50.0000, 0.0000, -2.5000), 4.3065),
    ((50.0000, 2.5000, 0.0000), (73.0000, 25.0000, -18.0000), 27.1492),
    ((50.0000, 2.5000, 0.0000), (61.0000, -5.0000, 29.0000), 22.8977),
    ((50.0000, 2.5000, 0.0000), (56.0000, -27.0000, -3.0000), 31.9030),
    ((50.0000, 2.5000, 0.0000), (58.0000, 24.0000, 15.0000), 19.4535),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.1736, 0.5854), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.2972, 0.0000), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 1.8634, 0.5757), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.2592, 0.3350), 1.0000),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((61.2901, 3.7196, -5.3901), (61.4292, 2.2480, -4.9620), 1.8731),
    ((35.0831, -44.1164, 3.7933), (35.0232, -40.0716, 1.5901), 1.8645),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((36.4612, 47.8580, 18.3852), (36.2715, 50.5065, 21.2231), 1.4146),
    ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441),
    ((90.9257, -0.5406, -0.9208), (88.6381, -0.8985, -0.7239), 1.5381),
    ((6.7747, -0.2908, -2.4247), (5.8714, -0.0985, -2.2286), 0.6377),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]


def save(path, array):
    Image.fromarray(np.asarray(array, dtype=np.uint8)).save(path)


@pytest.mark.parametrize("lab1, lab2, expected", SHARMA_PAIRS, ids=[f"pair{i}" for i in range(1, 35)])
def test_BL_135_ciede2000_sharma_pairs(lab1, lab2, expected):
    assert delta_e.ciede2000(np.array(lab1), np.array(lab2)) == pytest.approx(expected, abs=1e-4)


def test_BL_135_ciede2000_sharma_table_is_whole():
    assert len(SHARMA_PAIRS) == 34


def test_BL_135_ciede2000_over_an_image_keeps_the_shape():
    pairs = np.array([row[:2] for row in SHARMA_PAIRS])  # (34, 2, 3)
    lab1 = np.broadcast_to(pairs[:, 0, :], (4, 34, 3))
    lab2 = np.broadcast_to(pairs[:, 1, :], (4, 34, 3))
    result = delta_e.ciede2000(lab1, lab2)
    assert result.shape == (4, 34)
    np.testing.assert_allclose(result[2], [row[2] for row in SHARMA_PAIRS], atol=1e-4)


def test_BL_135_ciede2000_symmetric_and_zero():
    rng = np.random.default_rng(135)
    lab1 = np.stack([rng.uniform(0, 100, 500), rng.uniform(-80, 80, 500), rng.uniform(-80, 80, 500)], axis=-1)
    lab2 = np.stack([rng.uniform(0, 100, 500), rng.uniform(-80, 80, 500), rng.uniform(-80, 80, 500)], axis=-1)
    np.testing.assert_allclose(delta_e.ciede2000(lab1, lab2), delta_e.ciede2000(lab2, lab1), atol=1e-9)
    np.testing.assert_array_equal(delta_e.ciede2000(lab1, lab1), np.zeros(500))
    assert (delta_e.ciede2000(lab1, lab2) >= 0).all()


def test_BL_135_visible_share(tmp_path):
    base = np.full((10, 10, 3), 128, dtype=np.uint8)
    changed = base.copy()
    changed[0, 0] = changed[4, 7] = changed[9, 9] = (255, 0, 0)  # a large colour step on 3 of 100 pixels
    save(tmp_path / "a.png", base)
    save(tmp_path / "b.png", changed)
    assert delta_e.visible_share(tmp_path / "a.png", tmp_path / "b.png") == pytest.approx(0.03)
    assert delta_e.visible_share(tmp_path / "b.png", tmp_path / "a.png") == pytest.approx(0.03)
    assert delta_e.visible_share(tmp_path / "a.png", tmp_path / "a.png") == 0.0
    assert delta_e.visible_share(tmp_path / "a.png", tmp_path / "b.png", threshold=1000.0) == 0.0
    save(tmp_path / "small.png", base[:5])
    with pytest.raises(ValueError):
        delta_e.visible_share(tmp_path / "a.png", tmp_path / "small.png")


def test_BL_135_visible_share_threshold_is_strictly_above(tmp_path):
    a = np.full((10, 10, 3), 100, dtype=np.uint8)
    b = a.copy()
    b[:5] = 110  # half the pixels one small grey step apart
    save(tmp_path / "a.png", a)
    save(tmp_path / "b.png", b)
    step = float(delta_e.ciede2000(delta_e.lab_of_png(tmp_path / "a.png")[0, 0],
                                   delta_e.lab_of_png(tmp_path / "b.png")[0, 0]))
    assert 0 < step
    assert delta_e.visible_share(tmp_path / "a.png", tmp_path / "b.png", threshold=step - 1e-6) == 0.5
    assert delta_e.visible_share(tmp_path / "a.png", tmp_path / "b.png", threshold=step) == 0.0


def test_BL_135_visible_share_ignores_the_alpha_channel(tmp_path):
    rgb = np.full((6, 6, 3), 90, dtype=np.uint8)
    rgba = np.concatenate([rgb, np.full((6, 6, 1), 7, dtype=np.uint8)], axis=-1)
    save(tmp_path / "rgb.png", rgb)
    save(tmp_path / "rgba.png", rgba)
    assert delta_e.visible_share(tmp_path / "rgb.png", tmp_path / "rgba.png") == 0.0
