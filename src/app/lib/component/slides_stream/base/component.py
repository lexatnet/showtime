import logging
from typing import TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import (
    GetMetadataRequest,
    GetMetadataResponse,
    MetadataControlChannel,
)
from app.lib.channel.slides_source import (
    SlidesData,
    SlidesSourceChannel,
    SlidesSourceState,
    SlidesSourceStateData,
)
from app.lib.channel.slides_stream import (
    SlidesStreamChannel,
    SlidesStreamPredictionData,
)
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
    SlidesStreamControlStateData,
)
from app.lib.component.base import BaseComponent
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.connection.envelope import now_ns
from app.lib.dto.connection.protocol import Protocol

from .api import BaseSlidesStreamAPI
from .history import (
    TRIGGER_BEAT,
    TRIGGER_INIT,
    TRIGGER_MANUAL,
    ShowHistory,
    ShowRecord,
)
from .metadata_cache import SlideMetadataCache
from .playlist import Playlist

T = TypeVar("T")


class BaseSlidesStreamComponent[T: BaseSlidesStreamComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent: QObject | None, *, config: T) -> None:
        super().__init__(parent, config=config)
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._slides_source_channel: SlidesSourceChannel | None = None
        self._slides_stream_channel: SlidesStreamChannel | None = None
        self._slides_stream_control_channel: SlidesStreamControlChannel | None = None
        self._metadata_control_channel: MetadataControlChannel | None = None
        self.playlist = Playlist()
        self._last_beat: Beat | None = None
        #: сколько источников beats_stream подключено (для предупреждения,
        #: когда react_to не задан и биты приходят из нескольких мест)
        self._beats_sources = 0
        self._metadata_cache = SlideMetadataCache()
        self._history = ShowHistory()
        #: триггер показа для emit_current_slide() из hook-скрипта
        self._emit_trigger: str | None = None
        #: список слайдов запрашивается один раз (см. on_signal_slides_source_state)
        self._slides_requested = False
        self.api: BaseSlidesStreamAPI = BaseSlidesStreamAPI(
            component=self, logger=self.logger, params=config.hooks
        )

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)
            return True
        if isinstance(channel, MetadataControlChannel):
            self.connect_metadata_control_channel(role=role, channel=channel)
            return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

    def connect_beats_stream_channel(
        self, role: ConnectionRole, channel: BeatsStreamChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.beats_stream_channel)
            self._beats_sources += 1
            if self._beats_sources > 1 and self.config.react_to is None:
                self.logger.warning(
                    "beats_stream: %d sources are linked and react_to is not set "
                    "— slides react to every source; set react_to to a list of "
                    "component names to choose",
                    self._beats_sources,
                )
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_source_channel(
        self, role: ConnectionRole, channel: SlidesSourceChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_source_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_channel(
        self, role: ConnectionRole, channel: SlidesStreamChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.slides_stream_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_slides_stream_control_channel(
        self, role: ConnectionRole, channel: SlidesStreamControlChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_control_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_metadata_control_channel(
        self, role: ConnectionRole, channel: MetadataControlChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.metadata_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_state.connect(self.on_signal_slides_source_state)
            channel.signal_slides.connect(self.on_signal_slides_source_slides)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_beats_stream_beat)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_action.connect(self.on_signal_slides_stream_control_action)
            channel.signal_get_state.connect(
                self.on_signal_slides_stream_control_get_state
            )
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    @property
    def metadata_control_channel(self) -> MetadataControlChannel:
        if self._metadata_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.METADATA_CONTROL}"
            channel = MetadataControlChannel(parent=self, objectName=channel_name)
            channel.signal_metadata.connect(self.on_signal_metadata_metadata)
            self._metadata_control_channel = channel
        return self._metadata_control_channel

    @property
    def metadata_control_channel_connected(self) -> bool:
        return self._metadata_control_channel is not None

    def on_signal_beats_stream_beat(self, beat: Beat):
        """Принять бит: отфильтровать по источнику, обновить `_last_beat`.

        `react_to` — три состояния: ``None`` (поле не задано) — принимаем
        биты всех подключённых источников, ``[]`` — не принимаем ничего,
        список — только перечисленные компоненты. Отклонённый бит не
        становится `_last_beat`: иначе ручной NEXT/PREV взял бы у него срок
        показа (у распознанного бита это измеренное прошлое).
        """
        if not self._accepts_beat(beat):
            if self.logger.isEnabledFor(logging.DEBUG):
                self.logger.debug("beat from %s skipped: not in react_to", beat.source)
            return
        self._last_beat = beat
        if self.api.on_recept_beat_script:
            self._emit_trigger = TRIGGER_BEAT
            try:
                self.api.on_recept_beat(beat=beat)
            finally:
                self._emit_trigger = None
        else:
            self.set_next_slide()
            self.emit_current_slide(trigger=TRIGGER_BEAT)

    def _accepts_beat(self, beat: Beat) -> bool:
        """Пускает ли `react_to` бит этого источника."""
        react_to = self.config.react_to
        if react_to is None:
            return True
        return beat.source in react_to

    def emit_current_slide(
        self, trigger: str | None = None, *, commit: bool | None = None
    ):
        """Отправить текущий слайд и предсказание следующего показа.

        ``trigger`` — триггер показа для истории: ``beat`` (бит), ``manual``
        (ручной NEXT/PREV), ``init`` (первичный показ/emit из хука вне бита).
        Явный аргумент сильнее контекста хука ``on_recept_beat``; без них —
        ``init``. Коммит выбора (``history_length``) происходит на показе с
        триггером ``beat``/``manual``, но не на PREV (``commit=False``) и не
        на ``init``.

        Оба события — timing: несут срок ``t_due_ns`` (D11). У слайда это
        момент, когда он должен быть на экране (``Beat.t_ns``), у предсказания
        — время следующей точки сетки (``Beat.next_ns``), к которому кеш
        пиксельных карт обязан успеть с подготовкой. Срок есть только у
        генерируемого бита phase-режима; у распознанного бита и в off/tempo
        будущее неизвестно — ``None`` (поведение старых конфигов не меняется,
        UI готовит слайды сразу, как раньше).

        Политика просрочки ``slides_stream`` — показать сразу и посчитать
        опоздание метриками канала (пропуск, как в ``beats_stream``, тут
        смысла не имеет: показать устаревший слайд хуже, чем не показать
        новый).

        Срок ставится только биту с плановой точкой (``origin == TIMELINE``):
        у принятого распознанного бита ``t_ns`` — измеренное прошлое, и срок
        в прошлом дал бы мгновенный показ и ложное опоздание в метрике.
        """
        if self.current_slide:
            resolved_trigger = trigger or self._emit_trigger or TRIGGER_INIT
            if commit is None:
                commit = resolved_trigger in (TRIGGER_BEAT, TRIGGER_MANUAL)
            beat = self._last_beat
            planned = beat is not None and beat.origin == BeatOrigin.TIMELINE
            due_ns = beat.t_ns if planned and beat is not None else None
            next_ns = beat.next_ns if planned and beat is not None else None
            self.send(
                self.slides_stream_channel,
                self.slides_stream_channel.signal_slide,
                self.current_slide,
                t_due_ns=due_ns,
            )
            self._record_show(trigger=resolved_trigger, commit=commit)
            self.send(
                self.slides_stream_channel,
                self.slides_stream_channel.signal_prediction,
                SlidesStreamPredictionData(
                    slides=self.api.on_prediction(beat=beat),
                    t_due_ns=next_ns,
                ),
                t_due_ns=next_ns,
            )
            self.send_state()

    def _record_show(self, *, trigger: str, commit: bool) -> None:
        """Записать эмиссию слайда в историю (кольцо и коммит выбора)."""
        slide = self.current_slide
        if slide is None:
            return
        beat = self._last_beat
        record = ShowRecord(
            path=slide.path,
            index=self.playlist.current_index,
            t_ns=now_ns(),
            trigger=trigger,
            pattern_name=beat.pattern_name if beat is not None else None,
            pattern_accent=(float(beat.pattern_accent) if beat is not None else None),
        )
        self._history.record(record)
        if commit:
            self._history.commit(slide.path)

    def on_signal_slides_source_state(self, data: SlidesSourceStateData):
        """Реакция на состояние источника: запросить список ОДИН раз.

        Источник эмитит ``READY`` дважды с разным смыслом: как ответ на
        ``get_state`` («готов отвечать») и по завершении каждого обхода
        («список готов»). Запрос списка на КАЖДОЕ ``READY`` замыкал петлю
        READY -> get_slides -> READY (обход папки в фоне без остановки),
        поэтому список запрашивается однократно; перезапрос — явным
        :meth:`request_slides`.
        """
        if data.state != SlidesSourceState.READY or self._slides_requested:
            return
        self.request_slides()

    def request_slides(self) -> None:
        """Запросить список слайдов у источника.

        Помечает запрос отправленным (последующие ``READY`` от источника
        его не дублируют) и отправляет ``signal_get_slides``. Публичный
        вход для перезапроса — например, при смене конфига источника;
        штатный путь — один запрос при старте, по ``READY`` от источника.
        """
        self._slides_requested = True
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_get_slides,
        )

    def on_signal_slides_source_slides(self, data: SlidesData):
        self.playlist.slides = data.slides
        if self.metadata_control_channel_connected:
            self.load_metadata()

    def load_metadata(self):
        ids = [slide.path for slide in self.playlist.slides]
        self.send(
            self.metadata_control_channel,
            self.metadata_control_channel.signal_get_metadata,
            GetMetadataRequest(ids=ids),
        )

    def on_signal_slides_stream_control_action(
        self, action: SlidesStreamControlActionData
    ):
        if len(self.playlist) > 0:
            if action.action == SlidesStreamControlAction.NEXT_SLIDE:
                self.set_next_slide()
                self.emit_current_slide(trigger=TRIGGER_MANUAL)
            elif action.action == SlidesStreamControlAction.PREV_SLIDE:
                self.set_previous_slide()
                self.emit_current_slide(trigger=TRIGGER_MANUAL, commit=False)
        else:
            self.logger.info("Slides is empty")

    def on_signal_slides_stream_control_get_state(self) -> None:
        """Ответить на запрос состояния UI (до получения слайдов — нули)."""
        self.send_state()

    def on_signal_metadata_metadata(self, data: GetMetadataResponse):
        self._metadata_cache.set(metas=data.data)
        if self.api.on_after_metadata_loaded_script:
            self.api.on_after_metadata_loaded()

    @property
    def current_slide(self) -> Slide | None:
        return self.playlist.current

    @property
    def metadata_cache(self) -> SlideMetadataCache:
        """Кэш метаданных слайдов (id -> Metadata)."""
        return self._metadata_cache

    @property
    def history(self) -> ShowHistory:
        """История показов: кольцо эмиссий и коммиты выборов."""
        return self._history

    @property
    def shown_total(self) -> int:
        """Всего эмиссий слайда (включая повторный показ после PREV)."""
        return self._history.shown_total

    @property
    def history_length(self) -> int:
        """Число коммитов выборов (без PREV)."""
        return self._history.history_length

    def set_next_slide(self):
        self.playlist.next()

    def set_previous_slide(self):
        self.playlist.previous()

    def set_current_slide(self, index: int):
        """Сделать текущим слайд с индексом ``index`` в плейлисте."""
        self.playlist.set_current(index)

    def on_signal_host_connected(self):
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_get_state,
        )

    def send_state(self):
        self.send(
            self.slides_stream_control_channel,
            self.slides_stream_control_channel.signal_state,
            SlidesStreamControlStateData(
                slides_count=len(self.playlist),
                current_slide_index=self.playlist.current_index,
            ),
        )

    @property
    def slides(self) -> list[Slide]:
        return self.playlist.slides

    @slides.setter
    def slides(self, slides: list[Slide]):
        self.playlist.slides = slides


__all__ = ["BaseSlidesStreamComponent"]
