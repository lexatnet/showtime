import copy
import logging
import traceback
from app.beat.beat import Beat
from app.beat.beat_stream import BeatStream
from app.lib.expressions import Expression, Context, ContextValue
from app.beat.beat_receptor import BeatReceptor

logger = logging.getLogger(__name__)


class BeatFilter(BeatReceptor):
    def __init__(
        self, beat_receptor: BeatReceptor, predicate: Expression, context: Context
    ):
        self._predicate = predicate
        self._expression = None
        self._beat_stream = BeatStream(receptor=beat_receptor)
        self._context = context

    @property
    def expression(self):
        if self._expression is None:
            self._expression = Expression(self._predicate)
        return self._expression

    def recept_beat(self, beat: Beat):
        try:
            context = copy.deepcopy(self._context)
            context.add("beat.pattern_id", beat.pattern_id)
            context.add("beat.pattern_name", beat.pattern_name)
            context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
            context.add("beat.pattern_accent", ContextValue(float, beat.pattern_accent))
            logger.info("beat.pattern_accent = %s", context.get("beat.pattern_accent"))
            if self.expression.eval(context=context):
                self._beat_stream.beat(beat)
            else:
                logging.info(
                    "Beat %s skipped due to %s evaluated to False.",
                    beat,
                    self._predicate,
                )
        except Exception as ex:
            logging.warning(
                f"Beat %s skipped due to %s with context %s",
                beat,
                traceback.format_exception(ex),
                context,
            )
