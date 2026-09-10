"""Тесты конфигурации стратегий масштабирования отображения (display)."""

import pytest
from marshmallow import ValidationError

from app.lib.config.component.ui.main.schema import (
    MainUIMainWindowConfigSchema,
    MainUIDisplayConfigSchema,
)
from app.lib.dto.component.ui.main.config import (
    MainUIDisplayConfig,
    MainUIDisplayScaleMode,
)


class TestDisplayScaleModeEnum:
    """Проверка состава enum стратегий масштабирования."""

    def test_all_modes_present(self):
        expected = {
            "fit",
            "stretch",
            "fill",
            "fit_width",
            "fit_height",
            "fit_color_bg",
            "fit_blur_bg",
            "fit_blur_mirror_bg",
            "fit_blur_gradient_bg",
            "original_size",
            "ken_burns",
        }
        assert {mode.value for mode in MainUIDisplayScaleMode} == expected


class TestMainUIDisplayConfigSchema:
    """Проверка схемы под-секции display."""

    def test_load_defaults(self):
        result = MainUIDisplayConfigSchema().load({})
        assert result.scale_mode == MainUIDisplayScaleMode.FIT
        assert result.background_color == "#000000"
        assert result.blur_radius == pytest.approx(30.0)

    def test_load_full(self):
        result = MainUIDisplayConfigSchema().load(
            {
                "scale_mode": "fit_blur_bg",
                "background_color": "#101010",
                "blur_radius": 55.5,
            }
        )
        assert result.scale_mode == MainUIDisplayScaleMode.FIT_BLUR_BG
        assert result.background_color == "#101010"
        assert result.blur_radius == pytest.approx(55.5)

    @pytest.mark.parametrize(
        "value",
        [
            "fit",
            "stretch",
            "fill",
            "fit_width",
            "fit_height",
            "fit_color_bg",
            "fit_blur_bg",
            "fit_blur_mirror_bg",
            "fit_blur_gradient_bg",
            "original_size",
            "ken_burns",
        ],
    )
    def test_load_all_modes_valid(self, value):
        result = MainUIDisplayConfigSchema().load({"scale_mode": value})
        assert result.scale_mode == MainUIDisplayScaleMode(value)

    def test_load_invalid_mode_raises(self):
        with pytest.raises(ValidationError):
            MainUIDisplayConfigSchema().load({"scale_mode": "magic-mode"})

    def test_load_invalid_blur_radius_type_raises(self):
        with pytest.raises(ValidationError):
            MainUIDisplayConfigSchema().load({"blur_radius": "abc"})


class TestMainWindowConfigWithDisplay:
    """Проверка проброса display в MainUIMainWindowConfig."""

    def test_display_absent_by_default(self):
        result = MainUIMainWindowConfigSchema().load({})
        assert result.display is None

    def test_display_loaded(self):
        result = MainUIMainWindowConfigSchema().load(
            {"display": {"scale_mode": "fill", "blur_radius": 10}}
        )
        assert isinstance(result.display, MainUIDisplayConfig)
        assert result.display.scale_mode == MainUIDisplayScaleMode.FILL
        assert result.display.blur_radius == pytest.approx(10.0)

    def test_display_invalid_mode_raises(self):
        with pytest.raises(ValidationError):
            MainUIMainWindowConfigSchema().load(
                {"display": {"scale_mode": "wrong"}}
            )
