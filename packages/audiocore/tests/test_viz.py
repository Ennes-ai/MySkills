"""The maths behind the named graphs, checked on data with known answers."""

import numpy as np
import pytest

from audiocore.viz import density_surface, principal_axes, spectrogram_surface

RNG = np.random.default_rng(0)


def test_density_integrates_to_one():
    x, y = RNG.normal(0, 2, 2000), RNG.normal(1, 3, 2000)
    gx, gy, rho, _ = density_surface(x, y, pad=8)
    cell = (gx[1] - gx[0]) * (gy[1] - gy[0])
    assert rho.sum() * cell == pytest.approx(1.0, abs=0.03)


def test_highest_density_regions_hold_their_mass():
    # The 50% level curve should enclose about half of the points.
    x, y = RNG.normal(0, 2, 3000), RNG.normal(0, 2, 3000)
    gx, gy, rho, levels = density_surface(x, y, pad=8)
    ix = np.clip(np.searchsorted(gx, x), 0, gx.size - 1)
    iy = np.clip(np.searchsorted(gy, y), 0, gy.size - 1)
    inside = rho[iy, ix] >= levels[0.5]
    assert inside.mean() == pytest.approx(0.5, abs=0.06)
    assert levels[0.95] < levels[0.8] < levels[0.5]


def test_principal_axes_of_correlated_cloud():
    x = RNG.normal(0, 3, 5000)
    y = 0.5 * x + RNG.normal(0, 1, 5000)  # pitch rises 0.5 st per dB, plus noise
    pa = principal_axes(x, y)
    assert pa["slope_st_per_db"] == pytest.approx(0.5, abs=0.03)
    assert pa["r"] == pytest.approx(0.5 * 3 / np.sqrt(0.25 * 9 + 1), abs=0.03)
    assert pa["eigvals"][0] > pa["eigvals"][1]


def test_spectrogram_ridge_at_tone_frequency():
    sr = 16_000
    t = np.arange(sr) / sr
    y = 0.5 * np.sin(2 * np.pi * 440 * t)
    times, freqs, S = spectrogram_surface(y, sr)
    peak_f = freqs[np.argmax(S[:, S.shape[1] // 2])]
    assert peak_f == pytest.approx(440, abs=freqs[1] - freqs[0])
    assert S.max() == pytest.approx(0.0, abs=0.01)  # dB relative to the loudest bin
    assert S.min() >= -60.0
