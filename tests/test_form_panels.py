"""Тесты этапа A6: form-панели (dock/оверлей/модально) и форма метаданных."""

from app.lib.component.ui.main.form_panels import SlideMetadataForm
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.component.ui.main.tags.autocomplete_tags import AutoCompleteTagsWidget
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.metadata.metadata import Metadata

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "slides_stream_info", "area": "corner"}],
}

_OVERLAY_WITH_FORM = {
    "layout": {
        "type": "grid",
        "rows": [
            {"stretch_factor": 1, "row": 0},
            {"stretch_factor": 1, "row": 1},
        ],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}},
            {"name": "form", "row": 1, "column": 0, "layout": {"type": "vbox"}},
        ],
    },
    "widgets": [
        {"type": "slides_stream_info", "area": "corner"},
        {"type": "slide_metadata_form", "area": "form"},
    ],
}


def _load_window(main_window: dict) -> MainWindow:
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


class TestSlideMetadataForm:
    def test_on_slide_metadata_fills(self, qapp):
        form = SlideMetadataForm()
        metadata = Metadata(id="slide1", tags=["a", "b"], rate=7)
        form.on_slide_metadata(metadata)
        assert form._tags_widget.get_tags() == ["a", "b"]
        assert form._tags_widget.tags_list == ["a", "b"]
        assert form._rate_combo.currentData() == 7
        form.deleteLater()

    def test_on_slide_metadata_none_clears(self, qapp):
        form = SlideMetadataForm()
        form.on_slide_metadata(Metadata(id="s1", tags=["a"], rate=1))
        form.on_slide_metadata(None)
        assert form._tags_widget.get_tags() == []
        assert form._rate_combo.currentData() is None
        form.deleteLater()

    def test_suggestions_provider(self, qapp):
        """on_slide_metadata подтягивает свежие подсказки от поставщика."""
        form = SlideMetadataForm()
        pool: list = []
        form.set_suggestions_provider(lambda: pool)
        pool[:] = ["base", "arch"]
        form.on_slide_metadata(Metadata(id="s", tags=[], rate=None))
        assert form._tags_widget.suggestions == ["base", "arch"]
        pool[:] = ["base", "arch", "extra"]
        form.on_slide_metadata(Metadata(id="s", tags=["base"], rate=None))
        assert form._tags_widget.suggestions == ["base", "arch", "extra"]
        form.deleteLater()

    def test_apply_saves_tags_and_rate(self, qapp):
        form = SlideMetadataForm()
        metadata = Metadata(id="slide1", tags=[], rate=None)
        form.on_slide_metadata(metadata)
        saved: list = []
        form.set_save_callback(saved.append)
        form._tags_widget.commit_tag("x")
        form._tags_widget.commit_tag("y")
        form._rate_combo.setCurrentIndex(3)  # оценка 3 (индекс 0 — «—»)
        form._on_apply()
        assert len(saved) == 1
        assert metadata.tags == ["x", "y"]
        assert metadata.rate == 3

    def test_apply_removes_tags(self, qapp):
        """Убранные в форме капсулы удаляются из метаданных при сохранении."""
        form = SlideMetadataForm()
        metadata = Metadata(id="slide1", tags=["a", "b"], rate=None)
        form.on_slide_metadata(metadata)
        form.set_save_callback(lambda m: None)
        form._tags_widget.remove_tag("a")
        form._on_apply()
        assert metadata.tags == ["b"]
        form.deleteLater()

    def test_set_tags_does_not_emit_changed(self, qapp):
        """Программное заполнение не считается правкой пользователя."""
        widget = AutoCompleteTagsWidget(suggestions=["a", "b"])
        fired: list = []
        widget.tags_changed.connect(fired.append)
        widget.set_tags(["a", "c"])
        assert widget.get_tags() == ["a", "c"]
        assert fired == []
        widget.deleteLater()

    def test_apply_without_metadata_noop(self, qapp):
        form = SlideMetadataForm()
        saved: list = []
        form.set_save_callback(saved.append)
        form._on_apply()
        assert saved == []
        form.deleteLater()

    def test_apply_without_callback_noop(self, qapp):
        form = SlideMetadataForm()
        metadata = Metadata(id="s", tags=[], rate=None)
        form.on_slide_metadata(metadata)
        form._on_apply()  # не роняет
        form.deleteLater()


class TestPlacement:
    def test_form_in_dock_panel(self, qapp):
        """Форма в docks.widgets: живёт в панели, получает метаданные."""
        window = _load_window(
            {"docks": {"widgets": [{"type": "slide_metadata_form", "area": "right"}]}}
        )
        qapp.processEvents()
        assert "slide_metadata_form" in window.docks
        form = window.slide_metadata_form_widget
        assert form is window._overlay_factory.widget_registry["slide_metadata_form"]
        # и физически это вкладка панели
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QTabWidget

        tabs = window.docks["slide_metadata_form"].widget()
        assert isinstance(tabs, QTabWidget) and tabs.indexOf(form) != -1  # type: ignore[arg-type]
        # проброс slide_metadata -> форма
        window.slide_metadata = Metadata(id="s1", tags=["t"], rate=3)
        assert form._tags_widget.get_tags() == ["t"]
        # форма сохраняет через push_slide_metadata (spy на сигнал)
        spy: list = []
        window.signal_set_slide_metadata.connect(spy.append)
        form.on_slide_metadata(Metadata(id="s2", tags=["n"], rate=5))
        form._on_apply()
        assert len(spy) == 1
        window.deleteLater()

    def test_form_in_overlay(self, qapp):
        """Форма в overlay.widgets: живёт в секции оверлея."""
        window = _load_window({"overlay": _OVERLAY_WITH_FORM})
        qapp.processEvents()
        assert window.slide_metadata_form_widget is not None
        assert "slide_metadata_form" not in window.docks
        # parent — AreasLayout-секция внутри оверлея; поднимаемся до оверлея
        parent = window.slide_metadata_form_widget.parentWidget()
        chain = []
        while parent is not None:
            chain.append(parent)
            parent = parent.parentWidget()
        assert window.overlay in chain
        window.deleteLater()

    def test_form_gets_suggestions_provider(self, qapp):
        """Окно подключает поставщик подсказок к форме (панель)."""
        window = _load_window(
            {"docks": {"widgets": [{"type": "slide_metadata_form", "area": "left"}]}}
        )
        qapp.processEvents()
        form = window.slide_metadata_form_widget
        assert form is not None
        window.on_all_tags(["base1"])
        window.slide_metadata = Metadata(id="s", tags=[], rate=None)
        qapp.processEvents()
        assert form._tags_widget.suggestions == ["base1"]
        window.deleteLater()

    def test_modal_fallback_when_not_placed(self, qapp, monkeypatch):
        """Форма не размещена: show_tags_dialog идёт модальным путём."""
        window = _load_window({"overlay": _OVERLAY})
        window.slide_metadata = Metadata(id="s", tags=[], rate=None)
        called: list = []
        monkeypatch.setattr(
            window._tags_controller,
            "show_tags_dialog",
            lambda metadata: called.append(metadata),
        )
        window.show_tags_dialog()
        assert len(called) == 1
        window.deleteLater()

    def test_modal_suppressed_when_form_placed(self, qapp, monkeypatch):
        """Форма размещена в панели: модальный путь НЕ вызывается."""
        window = _load_window(
            {"docks": {"widgets": [{"type": "slide_metadata_form", "area": "left"}]}}
        )
        window.slide_metadata = Metadata(id="s", tags=[], rate=None)
        called: list = []
        monkeypatch.setattr(
            window._tags_controller,
            "show_tags_dialog",
            lambda metadata: called.append(metadata),
        )
        window.show_tags_dialog()
        assert called == []
        window.deleteLater()

    def test_modal_when_dock_closed(self, qapp, monkeypatch):
        """Форма в панели, панель закрыта: модальный путь возвращается."""
        window = _load_window(
            {"docks": {"widgets": [{"type": "slide_metadata_form", "area": "left"}]}}
        )
        window.slide_metadata = Metadata(id="s", tags=[], rate=None)
        dock = window.docks["slide_metadata_form"]
        dock.close()
        qapp.processEvents()
        assert not dock.isVisible()
        called: list = []
        monkeypatch.setattr(
            window._tags_controller,
            "show_tags_dialog",
            lambda metadata: called.append(metadata),
        )
        window.show_tags_dialog()
        assert len(called) == 1
        dock.show()
        window.show_tags_dialog()
        assert len(called) == 1  # панель снова видна — модаль не нужна
        window.deleteLater()

    def test_modal_suppressed_when_form_in_overlay(self, qapp, monkeypatch):
        """Форма размещена в оверлее: модальный путь НЕ вызывается."""
        window = _load_window({"overlay": _OVERLAY_WITH_FORM})
        window.slide_metadata = Metadata(id="s", tags=[], rate=None)
        called: list = []
        monkeypatch.setattr(
            window._tags_controller,
            "show_tags_dialog",
            lambda metadata: called.append(metadata),
        )
        window.show_tags_dialog()
        assert called == []
        window.deleteLater()

    def test_registry_sync_after_overlay_rebuild(self, qapp):
        """rebuild_overlay: форма из реестра, колбэк переподключён."""
        window = _load_window({"overlay": _OVERLAY})
        qapp.processEvents()
        component = MainUIComponentConfigSchema().load(
            {
                "name": "ui",
                "type": "ui_main",
                "main_window": {"overlay": _OVERLAY_WITH_FORM},
            }
        )
        window.apply_overlay_config(component.main_window.overlay)
        qapp.processEvents()
        form = window.slide_metadata_form_widget
        assert form is not None
        # форма принадлежит НОВОМУ оверлею (не старому)
        parent = form.parentWidget()
        chain = []
        while parent is not None:
            chain.append(parent)
            parent = parent.parentWidget()
        assert window.overlay in chain
        window.deleteLater()
