import copy
import logging
import traceback
from app.beat.beat import Beat
from app.beat.beats_stream import BeatsStream
from app.lib.expressions import Expression, Context, ContextValue
from app.beat.beats_receptor import BeatsReceptor

logger = logging.getLogger(__name__)


class BeatFilter(BeatsReceptor):
    def __init__(
        self, beat_receptor: BeatsReceptor, predicate: Expression, context: Context
    ):
        self._predicate = predicate
        self._expression = None
        self._beat_stream = BeatsStream(receptor=beat_receptor)
        self._context = context

    @property
    def expression(self):
        if self._expression is None:
            self._expression = Expression(self._predicate)
        return self._expression

    def recept_beat(self, beat: Beat):
        try:
            context = self.get_beat_context(beat=beat)
            expression_context = {"load_from_context": lambda name: context.get(name)}
            if self.expression.eval(context=expression_context):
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

    def get_beat_context(self, beat: Beat):
        context = copy.deepcopy(self._context)
        context.add("beat.pattern_id", beat.pattern_id)
        context.add("beat.pattern_name", beat.pattern_name)
        context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
        context.add("beat.pattern_accent", ContextValue(float, beat.pattern_accent))
        return context
